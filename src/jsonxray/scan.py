"""Reading the file without holding it.

The whole promise of this tool is that it works on the file you actually have,
which is bigger than memory. That rules out ``json.load`` on an array, and it
rules out reading all the lines. Both modes here yield one record at a time and
never retain more than the record in hand.

Two input shapes are supported, because both turn up constantly:

* **JSON Lines** -- one JSON value per line. The common case, and trivially
  streamable.
* **A single JSON array** -- ``[{...}, {...}, ...]``, often pretty-printed
  across many lines, which is what most "export to JSON" buttons produce.
  ``json.load`` on one of these is exactly the out-of-memory failure people
  hit, so it is streamed with an incremental decoder instead.
"""

from __future__ import annotations

import io
import json
import os
from collections.abc import Iterator
from typing import IO

from .profile import Profile

__all__ = ["ScanError", "detect_format", "scan"]

#: Chunk size for the array reader. Big enough that the syscall overhead
#: disappears, small enough that a pathological single record does not spike
#: memory by more than a few megabytes.
CHUNK = 1 << 16

#: A single JSON value larger than this aborts the array reader. Without a
#: cap, one unterminated bracket turns bounded aggregate memory into "read the
#: whole file into a buffer", which is the failure this module exists to avoid.
MAX_VALUE_BYTES = 64 << 20


def _reject_nonfinite(token: str) -> None:
    raise ValueError(f"{token} is not valid JSON")


STRICT_DECODER = json.JSONDecoder(parse_constant=_reject_nonfinite)


class ScanError(Exception):
    """The input could not be read as JSON at all."""


def detect_format(head: str) -> str:
    """Guess ``jsonl`` or ``array`` from the first bytes of the file.

    A leading ``[`` means a JSON array *unless* the whole first line parses on
    its own, which is the case for a JSON Lines file whose records happen to
    be arrays. Getting that backwards would read a valid JSONL file as one
    enormous malformed array, so the ambiguous case is resolved by trying.
    """
    stripped = head.lstrip("\ufeff").lstrip()
    if not stripped:
        return "jsonl"
    if not stripped.startswith("["):
        return "jsonl"
    first_line = stripped.split("\n", 1)[0].rstrip()
    try:
        STRICT_DECODER.decode(first_line)
    except ValueError:
        return "array"
    return "jsonl"


def scan(
    stream: IO[str],
    profile: Profile,
    *,
    fmt: str = "auto",
    limit: int | None = None,
    max_record_bytes: int | None = None,
) -> Profile:
    """Fill ``profile`` from ``stream``, one record at a time.

    ``limit`` stops after that many records and marks the profile truncated,
    which matters for honesty downstream: a percentage from the first thousand
    records of a sorted file is not a percentage of the file, and the renderer
    says so.
    """
    profile.record_size_limit = max_record_bytes
    if fmt == "auto":
        fmt, stream = _sniff(stream)
    if fmt == "array":
        records = _iter_array(stream, profile)
    elif fmt == "jsonl":
        records = _iter_lines(stream, profile)
    else:
        raise ScanError(f"unknown format: {fmt}")

    for lineno, record in records:
        try:
            profile.add_record(record, lineno)
        except RecursionError:
            raise ScanError(
                "JSON nesting exceeded this Python runtime's limit while "
                f"profiling the record at line {lineno}"
            ) from None
        if limit is not None and profile.records >= limit:
            profile.truncated_at = limit
            break
    return profile


def _sniff(stream: IO[str]) -> tuple[str, IO[str]]:
    """Read a little, decide, and push it back.

    The peeked text is always pushed in front of the stream rather than
    rewound, and the caller must use the returned wrapper. Discarding it
    silently drops the first 64 KB of the input.

    Rewinding is not attempted at all, because there is no way to ask a
    stream whether it worked. A pipe on Windows answers ``seekable()`` with
    True, accepts ``seek(0)`` without raising, and then reports ``tell() ==
    0`` -- while the data is gone and every subsequent read returns "". Every
    indicator lies, so trusting any of them made ``jsonxray -`` report "no
    JSON records" for input that was perfectly good. Pushing the text back is
    correct on every stream and costs one branch per read until the head is
    consumed.
    """
    head = stream.read(CHUNK)
    if head == "":
        return "jsonl", stream
    if head.startswith("\ufeff"):
        head = head[1:]
    return detect_format(head), _prepend(stream, head)


class _Prepended(io.TextIOBase):
    """A text stream with some already-read text pushed back on the front."""

    def __init__(self, head: str, rest: IO[str]) -> None:
        self._head = head
        self._rest = rest

    def read(self, size: int = -1) -> str:
        if self._head:
            if size is None or size < 0:
                out, self._head = self._head, ""
                return out + self._rest.read()
            out, self._head = self._head[:size], self._head[size:]
            if len(out) < size:
                out += self._rest.read(size - len(out))
            return out
        return self._rest.read(size)

    def readline(self, size: int = -1) -> str:  # type: ignore[override]
        if not self._head:
            return self._rest.readline(size)
        index = self._head.find("\n")
        if index >= 0:
            out, self._head = self._head[: index + 1], self._head[index + 1 :]
            return out
        # The pushed-back text runs past the end of the buffer without a
        # newline, so the rest of this line is still in the underlying stream.
        out, self._head = self._head, ""
        return out + self._rest.readline()

    def __iter__(self) -> Iterator[str]:
        while True:
            line = self.readline()
            if not line:
                return
            yield line


def _prepend(stream: IO[str], head: str) -> IO[str]:
    return _Prepended(head, stream)  # type: ignore[return-value]


def _iter_lines(stream: IO[str], profile: Profile) -> Iterator[tuple[int, object]]:
    """One JSON value per line, skipping blanks, surviving bad lines.

    A malformed line is recorded and stepped over rather than raised. A 40 GB
    export with nine broken lines in it is still worth profiling, and finding
    out *which* nine is usually the reason for running this at all.
    """
    for lineno, line in enumerate(stream, start=1):
        profile.bytes_read += _byte_length(line)
        payload = _without_line_ending(line)
        if lineno == 1:
            payload = payload.lstrip("\ufeff")
        stripped = payload.strip()
        if not stripped:
            profile.blank_lines += 1
            continue
        profile.observe_record_size(lineno, _byte_length(payload))
        invalid_at = _invalid_utf8_offset(payload)
        if invalid_at is not None:
            profile.add_malformed(lineno, f"invalid UTF-8 at record byte {invalid_at}")
            continue
        try:
            yield lineno, STRICT_DECODER.decode(stripped)
        except RecursionError:
            raise ScanError(
                "JSON nesting exceeded this Python runtime's parsing limit "
                f"at line {lineno}"
            ) from None
        except ValueError as exc:
            profile.add_malformed(lineno, str(exc))


def _iter_array(stream: IO[str], profile: Profile) -> Iterator[tuple[int, object]]:
    """Values from a single top-level JSON array, decoded incrementally.

    ``raw_decode`` parses one value from the front of a buffer and reports
    where it stopped, which is enough to walk an arbitrarily long array while
    only ever holding one element plus whatever has been read but not yet
    consumed.

    Line numbers are tracked by counting newlines through the consumed text,
    so a reported position still points at somewhere the user can open.
    """
    decoder = STRICT_DECODER
    buffer = ""
    lineno = 1
    started = False
    finished = False
    state = "value_or_end"

    while True:
        chunk = stream.read(CHUNK)
        eof = chunk == ""
        if chunk:
            profile.bytes_read += _byte_length(chunk)
            buffer += chunk

        if not started:
            index = _skip_space(buffer, 0)
            if index >= len(buffer):
                if eof:
                    raise ScanError("expected a JSON array at the start of the input")
                continue
            if buffer[index] != "[":
                raise ScanError("expected a JSON array at the start of the input")
            lineno += buffer.count("\n", 0, index + 1)
            buffer = buffer[index + 1 :]
            started = True

        while True:
            index = _skip_space(buffer, 0)
            if index >= len(buffer):
                lineno += buffer.count("\n")
                buffer = ""
                if eof:
                    if not finished:
                        profile.add_malformed(
                            lineno, "unterminated top-level JSON array"
                        )
                    return
                break

            token_line = lineno + buffer.count("\n", 0, index)
            if finished:
                profile.add_malformed(token_line, "trailing data after top-level array")
                return

            token = buffer[index]
            if state == "separator_or_end":
                if token == ",":
                    lineno += buffer.count("\n", 0, index + 1)
                    buffer = buffer[index + 1 :]
                    state = "value"
                    continue
                if token == "]":
                    lineno += buffer.count("\n", 0, index + 1)
                    buffer = buffer[index + 1 :]
                    finished = True
                    continue
                profile.add_malformed(
                    token_line, "expected ',' or ']' after array element"
                )
                return

            if token == ",":
                message = (
                    "expected an array value after ','"
                    if state == "value"
                    else "unexpected ',' before first array value"
                )
                profile.add_malformed(token_line, message)
                return
            if token == "]":
                if state == "value":
                    profile.add_malformed(
                        token_line, "expected an array value after ','"
                    )
                    return
                lineno += buffer.count("\n", 0, index + 1)
                buffer = buffer[index + 1 :]
                finished = True
                continue
            try:
                value, end = decoder.raw_decode(buffer, index)
            except RecursionError:
                raise ScanError(
                    "JSON nesting exceeded this Python runtime's parsing limit "
                    f"at line {token_line}"
                ) from None
            except ValueError:
                # Either the element is genuinely broken, or it is merely
                # split across the chunk boundary. Only the absence of more
                # input can tell the two apart.
                if eof:
                    profile.add_malformed(
                        token_line,
                        "unterminated or invalid array element",
                    )
                    return
                if _byte_length(buffer) > MAX_VALUE_BYTES:
                    raise ScanError(
                        "a single JSON value exceeded "
                        f"{MAX_VALUE_BYTES // (1 << 20)} MB; this does not look "
                        "like an array of records"
                    ) from None
                break
            value_line = token_line
            raw_value = buffer[index:end]
            profile.observe_record_size(value_line, _byte_length(raw_value))
            invalid_at = _invalid_utf8_offset(raw_value)
            if invalid_at is not None:
                profile.add_malformed(
                    value_line, f"invalid UTF-8 at record byte {invalid_at}"
                )
            else:
                yield value_line, value
            lineno += buffer.count("\n", 0, end)
            buffer = buffer[end:]
            state = "separator_or_end"

        if eof:
            return


def _skip_space(text: str, index: int) -> int:
    while index < len(text) and text[index] in " \t\r\n":
        index += 1
    return index


def _byte_length(text: str) -> int:
    """Recover exact input bytes when the stream used ``surrogateescape``."""
    return len(text.encode("utf-8", errors="surrogateescape"))


def _without_line_ending(line: str) -> str:
    if line.endswith("\n"):
        line = line[:-1]
        if line.endswith("\r"):
            line = line[:-1]
    return line


def _invalid_utf8_offset(text: str) -> int | None:
    for index, char in enumerate(text):
        if "\udc80" <= char <= "\udcff":
            return _byte_length(text[:index]) + 1
    return None


def open_source(path: str) -> tuple[IO[str], str]:
    """Open ``path`` for scanning, or stdin when it is ``-``.

    Invalid UTF-8 bytes survive as reversible surrogate code points. The line
    scanner can then identify the exact record without either aborting a huge
    file or silently changing the byte into valid replacement-character data.
    """
    if path == "-":
        import sys

        reconfigure = getattr(sys.stdin, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="surrogateescape")
        return sys.stdin, "-"
    if not os.path.exists(path):
        raise ScanError(f"no such file: {path}")
    # Deliberately returned open: the caller streams from it and closes it.
    # A context manager here would close the file before a single record
    # had been read.
    handle = open(  # noqa: SIM115
        path, encoding="utf-8", errors="surrogateescape", newline=""
    )
    return handle, path

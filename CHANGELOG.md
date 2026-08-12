# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.1] - 2026-08-12

### Fixed

- The incremental top-level array reader now rejects missing separators,
  leading, repeated, and trailing commas, missing closing brackets, and
  non-whitespace after the array. These structural errors are retained as
  bounded malformed evidence, so `--fail-on-malformed` exits 2 instead of
  silently passing invalid JSON.
- JSON nesting that exceeds the active Python runtime's decoding or profiling
  limit now returns a concise tool error with the source line instead of
  leaking a `RecursionError` traceback.

### Documentation

- Documented the unavoidable auto-detection ambiguity between a compact
  single-line JSON array and a JSONL file containing one array-valued record;
  `--format array` selects array elements explicitly.

## [0.2.0] - 2026-08-11

### Added

- `--max-record-bytes SIZE` scans the full input, reports every record above a
  consumer's byte budget, keeps bounded line-and-size evidence, and exits 2
  only after the profile is complete. Human-readable values such as `16MiB`
  and `16MB` are accepted.
- `--fail-on-malformed` turns malformed syntax, invalid UTF-8, and non-finite
  number tokens into an opt-in data-policy failure without changing the
  default continue-and-profile workflow.
- Machine-readable profiles now include the largest record size and line,
  the active size limit, and bounded examples plus the total over-limit count.

### Fixed

- Invalid UTF-8 bytes are no longer silently replaced with U+FFFD and then
  profiled as valid data. Their real line is reported and later records are
  still scanned.
- `bytes_read` and record sizes count encoded UTF-8 bytes rather than Python
  characters, so non-ASCII files are no longer under-reported.
- `NaN`, `Infinity`, and `-Infinity` are rejected because RFC 8259 does not
  permit them, despite Python's standard decoder accepting them by default.

### Documentation

- Replaced the unqualified constant-memory claim with the accurate bound:
  aggregate state is bounded, while memory still scales with the largest
  individual record.
- Added an evidence-backed alternatives comparison, explicit limitations,
  security policy, and contribution guide.

## [0.1.1] - 2026-08-03

### Fixed

- **Reading from a pipe profiled nothing.** `cat data.jsonl | jsonxray -`
  reported "stdin contained no JSON records" for input that was perfectly
  good. Format sniffing reads a chunk to decide between JSONL and a JSON
  array, then attempted to rewind; on a real pipe `seek(0)` neither raises
  nor rewinds, so the scanner was handed an exhausted stream.

  Nothing about the stream can be asked to detect this. A pipe answers
  `seekable()` with True, accepts `seek(0)` without complaint, and then
  reports `tell() == 0` -- while every subsequent read returns `""`. The
  peeked text is therefore always pushed back in front of the stream now
  rather than rewound, which is correct on every input.

  The test suite had covered this with a stream that refuses to seek, which
  is the honest behaviour and not the one real stdin has, so the suite passed
  while the feature was broken. It now also tests against a stream that
  claims to seek and does not.

## [0.1.0] - 2026-08-03

First release.

### Added

- Streaming profile of a JSON Lines file in constant memory: field tree with
  presence, type distribution, numeric and length statistics.
- Line numbers for every reported inconsistency, so a finding comes with
  somewhere to look.
- Absent and null counted separately, rather than collapsed into "optional".
- Presence quoted against the correct denominator: a nested field against its
  parent, a field inside an array against elements.
- Record shape ranking, surfacing the records furthest from the norm rather
  than merely the rarest.
- Bounded value tallies for enum detection, discarded rather than truncated
  once the bound is exceeded.
- Incremental decoding of a single top-level JSON array, for the
  pretty-printed exports that defeat `json.load`.
- `--save` and `--compare` for schema drift, with exit code 2 reserved for a
  breaking change and 1 for the tool failing.
- `--json`, `--limit`, `--only`, `--depth`, `--ascii`, and colour depth
  degradation with `NO_COLOR` support.

[0.1.0]: https://github.com/CAOShurong/jsonxray/releases/tag/v0.1.0
[0.1.1]: https://github.com/CAOShurong/jsonxray/releases/tag/v0.1.1
[0.2.0]: https://github.com/CAOShurong/jsonxray/releases/tag/v0.2.0
[0.2.1]: https://github.com/CAOShurong/jsonxray/releases/tag/v0.2.1

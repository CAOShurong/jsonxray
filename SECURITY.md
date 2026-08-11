# Security policy

## Supported versions

Security fixes are made on the latest released version. Upgrade before
reporting a problem that is already fixed there.

## Reporting a vulnerability

Please use GitHub's private vulnerability reporting flow at
<https://github.com/CAOShurong/jsonxray/security/advisories/new>. Do not put a
working exploit, private dataset, credentials, or personal data in a public
issue. Include the affected version, operating system, smallest safe
reproduction, expected impact, and whether untrusted input is required.

Ordinary correctness bugs and non-sensitive denial-of-service reports belong
in the [public issue tracker](https://github.com/CAOShurong/jsonxray/issues).

## Input and trust boundary

JSONXray reads local input and does not send it over the network. It does not
execute JSON values. Reports retain bounded line numbers, types, counts, and a
small set of scalar values; those values may still be sensitive, so review a
report before publishing it. Raw malformed lines are deliberately not echoed.

The scanner keeps aggregate state bounded, but it must hold the current record
in memory. A hostile single-line record can therefore consume memory in
proportion to that record, and deeply nested input can hit Python's recursion
limit. A top-level array element is capped at 64 MiB and fails as a tool error;
JSONL records have no built-in hard cap because `--max-record-bytes` is an
audit policy, not a destructive skip. Use operating-system resource limits
when inspecting untrusted data.

JSONXray is a diagnostic tool, not a sandbox, malware scanner, schema
validator, or data-loss-prevention system.

# Alternatives and gap decision

Research was refreshed on 2026-08-11 before JSONXray 0.2.0 was implemented.
The decision was to extend the existing zero-dependency scanner, not create a
second schema generator or dataframe reader.

| Tool | Maintained scope and license | Dependency and operating cost | Dirty/large JSONL behavior | Why it was not the complete answer |
|---|---|---|---|---|
| [GenSON 1.4.0](https://pypi.org/project/genson/) | JSON Schema generation and merging; MIT; released 2026-07-06 | No runtime dependencies; 24,484-byte universal wheel; Python 3.10+ | Accepts delimited objects and can merge a full stream into a schema | It produces a schema, not frequency, source-line, invalid-byte, or per-record byte-budget evidence. Reusing its schema builder would not provide the missing integrity ledger. |
| [quicktype 26.0.0](https://github.com/glideapps/quicktype/releases/tag/v26.0.0) | Generates types and converters from JSON/Schema/GraphQL; Apache-2.0; released 2026-07-20 | Node CLI with 16 direct runtime dependencies in its published manifest | Strong migration path when generated application types are the goal | It is code generation, not a bounded full-file profiler or a CI preflight for malformed and oversized source records. |
| [DuckDB 1.5.5](https://duckdb.org/docs/stable/data/json/loading_json) | Analytical database with JSON table inference; MIT; released 2026-07-22 | Native Python wheels were roughly 13–33 MB across published platforms; no service required | Samples 20,480 objects by default; `sample_size=-1` scans all; `ignore_errors` can continue on NDJSON parse failures | Excellent when the next step is SQL. Ignoring errors does not give JSONXray's bounded ledger of every over-limit record, and full inference has a higher install/migration cost than a 30 KB diagnostic CLI. |
| [Polars 1.43.2](https://docs.pola.rs/api/python/stable/reference/api/polars.scan_ndjson.html) | Lazy dataframe/query engine; MIT; current repository activity | Python package pulls a native runtime wheel (about 52.6 MB on Windows and 57.3 MB on manylinux x86-64 for 1.43.2) | Infers 100 rows by default; a full scan is available; `ignore_errors` returns null for schema mismatches | Excellent when users already use Polars. It does not explain the complete file's field/type frequencies with bounded line evidence, and adding it would abandon JSONXray's zero-dependency/platform fit. |
| [Apache Spark JSON](https://spark.apache.org/docs/latest/sql-data-sources-json.html) | Distributed schema inference and processing; Apache-2.0 | JVM and Spark cluster/local runtime; highest setup and operating cost here | `PERMISSIVE`, `DROPMALFORMED`, and `FAILFAST` modes; corrupt-record column can retain raw input | The right choice inside an existing Spark pipeline, but disproportionate for a one-file local diagnosis and not a drop-in CLI migration. |
| [Frictionless 5.19.0](https://pypi.org/project/frictionless/) | Broad tabular describe/validate/transform framework; MIT; released 2026-04-13 | 20 unconditional Python dependencies in its published metadata; JSON support adds optional packages | Rich validation reports and many data sources | Broader than JSONXray and optimized for tabular resource workflows. Adding it would increase install and supply-chain cost without solving byte-accurate JSONL record evidence more directly. |
| [`jq`](https://jqlang.org/manual/) | Mature JSON query/transform CLI; MIT | Small native executable; commonly preinstalled | Syntax errors fail the command; streaming mode is available | The best direct syntax check when fail-fast is enough. It does not combine a complete schema-frequency profile, continued malformed-line accounting, and a record-size policy ledger in one pass. |

## Evidence for the selected gap

- The [NDJSON specification](https://github.com/ndjson/ndjson-spec) requires
  UTF-8 and says unparsable JSON should raise an error. [JSON
  Lines](https://jsonlines.org/) also forbids a byte-order mark.
- [RFC 8259](https://www.rfc-editor.org/rfc/rfc8259) does not permit `NaN` or
  infinities. Python's decoder accepts them by default, so a strict callback is
  required rather than assuming the standard library default is conformant.
- Python's [`replace` codec error
  handler](https://docs.python.org/3/library/codecs.html#error-handlers) inserts
  U+FFFD. JSONXray 0.1.1 used it before parsing, which converted an invalid byte
  inside a quoted string into valid but changed data.
- [openai/codex#37673](https://github.com/openai/codex/issues/37673) documents
  valid JSONL records above a 16 MiB downstream limit being silently omitted;
  the requested diagnostics are counts, sizes, and positions. A separate
  [BOM-prefixed JSONL report](https://github.com/openai/codex/issues/28139)
  shows that one encoding artifact can block a real consumer.
- DuckDB, Polars, and Spark expose different fail/ignore/permissive choices.
  That confirms users need an explicit policy, while their install and
  migration costs make composition preferable: use JSONXray for diagnosis,
  then load with the engine already in the project.

## Security and compatibility decision

The implementation uses Python's reversible `surrogateescape` decoder so an
invalid source byte can be identified without echoing raw data or aborting the
rest of a large JSONL file. Only three malformed and three over-limit examples
are retained while total counts remain exact. The new gates are opt-in, so
existing exploratory commands keep their continue-and-profile behavior.

No alternative code was copied and no new runtime library was added. The
compared MIT and Apache-2.0 licenses are compatible with reference and
composition, but license compatibility alone was not a reason to add their
dependency or runtime cost.

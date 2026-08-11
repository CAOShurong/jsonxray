# Contributing

Issues and focused pull requests are welcome. Start with a reproducible input
and the exact command, stdout, stderr, and exit code. Never attach a private or
production dataset; reduce it to a synthetic fixture that preserves the bug.

## Development loop

```bash
python -m unittest discover -s tests -v
python -m pip install ruff build twine pillow
python -m ruff check src tests docs
python -m ruff format --check src tests docs
python docs/build_docs.py --check
python -m build
python -m twine check --strict dist/*
```

For a bug, add the smallest failing test first and observe it fail before the
implementation. Exercise the real `python -m jsonxray` entry point for CLI
changes. Tests involving large files must use deterministic synthetic data and
must state record count, byte size, runtime, and measurement method rather than
claiming a universal benchmark.

Keep runtime dependencies at zero unless the standard library cannot solve the
problem safely. A proposed dependency needs a current maintenance, license,
security, platform, size, and migration-cost comparison.

`README.md` is generated from `docs/readme_template.md`; edit the template and
run `python docs/build_docs.py`. Maintainers publish releases from version tags
after CI passes.

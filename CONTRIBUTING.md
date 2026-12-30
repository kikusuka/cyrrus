# Contributing to cyrrus

Thanks for your interest. cyrrus is AGPL-3.0 and maintained by Breezy Labs.

## Before you open a pull request

**Every contribution requires a signed CLA.** cyrrus may dual-license in the
future, which is only possible if contributors grant the project the right to
relicense their work. The CLA is short — see [`docs/CLA.md`](docs/CLA.md) —
and covers *all* contributions: code, docs, tests, and design input in issues.

By submitting a PR you are agreeing to the CLA. If you cannot agree to it,
please don't contribute; feel free to open an issue describing the idea
instead, and we'll discuss it.

## Development setup

```bash
git clone https://github.com/kikusuka/cyrrus.git
cd cyrrus/cyrrus            # the Python package lives in this subdirectory
python -m venv .venv
.venv/Scripts/activate      # Windows; use `source .venv/bin/activate` elsewhere
pip install -e ".[dev]"     # core + test dependencies (pytest, pytest-asyncio)
```

Optional extras: `pip install -e ".[pdf]"` (PDF ingestion),
`pip install -e ".[embeddings]"` (local embedding model),
`pip install -e ".[facts-onnx]"` or `".[facts-torch]"` (GLiNER fact
extraction tiers). The dashboard has no extra — it is stdlib-only.

## Running tests

```bash
pytest tests/ -x -q
```

Two tests in `tests/test_installer_binary_mode.py` fail on Git Bash for
Windows (`MINGW64` is not a recognised platform string). This is a known
environmental limitation, not a regression — they pass in CI on real shells.

## Conventions

- **Stdlib first.** The core package must stay dependency-free at runtime.
  New functionality that needs an optional dependency goes behind an extra or
  a config flag that degrades gracefully.
- **Evidence over claims.** Anything that changes memory quality needs a
  measured before/after in `docs/PROGRESS.md` (see existing entries for the
  format: scenario, numbers, honest caveats).
- **Traceable.** New context-injection paths must record a trace reason and
  appear in History — silent context stuffing is a bug, not a feature.
- **Versioned surfaces.** Config, HTTP API, and library API changes follow
  `docs/STABILITY.md`. Additive changes are fine; breaking changes need a
  deprecation window.
- Docs and comments match reality — state limitations plainly.

## Reporting bugs and requesting features

Open an issue on GitHub. For security reports, see `SECURITY.md` — do **not**
open public issues for vulnerabilities.

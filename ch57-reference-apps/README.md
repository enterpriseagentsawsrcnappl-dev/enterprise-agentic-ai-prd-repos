# ch57-reference-apps

**Book chapter 57: Building the EAIP Reference Implementation on AWS.** Reference application catalogue: threat model, architecture, eval suite and runbook for each app.

## Contents

| File | Purpose |
|---|---|
| `agentic/reference/catalog.py` | Reference application catalogue. |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Install

This repo installs on its own, with `agentic-core` alongside it. Run from the `prd-repos` folder:

```bash
pip install -e agentic-core
pip install -e ch57-reference-apps
```

## Tests

13 unit tests in `tests/unit/`.

```bash
cd ch57-reference-apps
pytest tests/unit
pytest tests/unit --cov=agentic --cov-report=term-missing   # line coverage
```

## Namespace

Python namespace `agentic.*` (PEP 420). This repo ships the modules under its own `agentic/` subpackage, plus the bundled copies listed above.

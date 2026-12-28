# ch53-governance

**Book chapter 53: Risk Management, Compliance and Auditability.** Append-only audit log with keyset pagination and CSV export.

## Contents

| File | Purpose |
|---|---|
| `agentic/governance/audit.py` | Audit log (security baseline: audit records for authentication, policy, tool and admin actions). |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Install

This repo installs on its own, with `agentic-core` alongside it. Run from the `prd-repos` folder:

```bash
pip install -e agentic-core
pip install -e ch53-governance
```

## Tests

10 unit tests in `tests/unit/`.

```bash
cd ch53-governance
pytest tests/unit
pytest tests/unit --cov=agentic --cov-report=term-missing   # line coverage
```

## Namespace

Python namespace `agentic.*` (PEP 420). This repo ships the modules under its own `agentic/` subpackage, plus the bundled copies listed above.

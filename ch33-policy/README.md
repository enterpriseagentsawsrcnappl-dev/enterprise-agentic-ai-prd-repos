# ch33-policy

**Book chapter 33: Tool Security, MCP Security and Runtime Enforcement.** OPA decision client (fails closed when OPA is unavailable) and the Rego policy with its tests.

## Contents

| File | Purpose |
|---|---|
| `agentic/policy/pdp.py` | Policy decision point: OPA over HTTP with fail-closed semantics. |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Third-party dependencies (pinned)

- `httpx==0.29.0`

## Install

This repo installs on its own, with `agentic-core` alongside it. Run from the `prd-repos` folder:

```bash
pip install -e agentic-core
pip install -e ch33-policy
```

## Tests

24 unit tests in `tests/unit/`.

```bash
cd ch33-policy
pytest tests/unit
pytest tests/unit --cov=agentic --cov-report=term-missing   # line coverage
```

## Namespace

Python namespace `agentic.*` (PEP 420). This repo ships the modules under its own `agentic/` subpackage, plus the bundled copies listed above.

# ch37-agent-memory

**Book chapter 37: Short-Term, Long-Term and Episodic Agent Memory.** Scoped, redacted and relevance-ranked agent memory with a retention purge.

## Contents

| File | Purpose |
|---|---|
| `agentic/memory/service.py` | Governed agent memory. |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Bundled from other chapters

These modules are copies of the owning repo's files, so this repo runs without it. Coverage omits them: they are tested in the owning repo. Update a copy when the owner changes.

| File | Owned by |
|---|---|
| `agentic/agent_sdk/contracts.py` | `ch11-agent-runtime-sdk` |

## Third-party dependencies (pinned)

- `psycopg[binary]==3.3.11`

## Install

This repo installs on its own, with `agentic-core` alongside it. Run from the `prd-repos` folder:

```bash
pip install -e agentic-core
pip install -e ch37-agent-memory
```

## Tests

24 unit tests in `tests/unit/`.

```bash
cd ch37-agent-memory
pytest tests/unit
pytest tests/unit --cov=agentic --cov-report=term-missing   # line coverage
```

## Namespace

Python namespace `agentic.*` (PEP 420). This repo ships the modules under its own `agentic/` subpackage, plus the bundled copies listed above.

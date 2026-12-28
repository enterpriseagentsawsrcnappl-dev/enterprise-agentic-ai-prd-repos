# ch11-agent-runtime-sdk

**Book chapter 11: Engineering a Production-Grade Agent Runtime.** Framework-neutral agent contracts (`AgentSpec`, `RunContext`, `AgentResult`, budgets, cancellation) and the run event store.

## Contents

| File | Purpose |
|---|---|
| `agentic/agent_sdk/contracts.py` | Framework-neutral Agent SDK contracts. |
| `agentic/agent_sdk/events.py` | Run event store: the event envelope (docs/architecture/api-conventions.md) persisted per run. |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Install

This repo installs on its own, with `agentic-core` alongside it. Run from the `prd-repos` folder:

```bash
pip install -e agentic-core
pip install -e ch11-agent-runtime-sdk
```

## Tests

26 unit tests in `tests/unit/`.

```bash
cd ch11-agent-runtime-sdk
pytest tests/unit
pytest tests/unit --cov=agentic --cov-report=term-missing   # line coverage
```

## Namespace

Python namespace `agentic.*` (PEP 420). This repo ships the modules under its own `agentic/` subpackage, plus the bundled copies listed above.

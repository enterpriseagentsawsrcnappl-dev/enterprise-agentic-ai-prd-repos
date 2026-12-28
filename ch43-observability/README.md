# ch43-observability

**Book chapter 43: Distributed Tracing and Observability for Multi-Agent Systems.** Metrics summary (KPIs, latency percentiles, per-agent and per-model breakdowns, timeseries) and the run trace built from the event store.

## Contents

| File | Purpose |
|---|---|
| `agentic/observability/metrics.py` | Operational views: run KPIs, cost by agent and model, and run traces. |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Install

This repo installs on its own, with `agentic-core` alongside it. Run from the `prd-repos` folder:

```bash
pip install -e agentic-core
pip install -e ch43-observability
```

## Tests

21 unit tests in `tests/unit/`.

```bash
cd ch43-observability
pytest tests/unit
pytest tests/unit --cov=agentic --cov-report=term-missing   # line coverage
```

## Namespace

Python namespace `agentic.*` (PEP 420). This repo ships the modules under its own `agentic/` subpackage, plus the bundled copies listed above.

# ch43-observability

**Book chapter 43: Distributed Tracing and Observability for Multi-Agent Systems.** Metrics summary (KPIs, latency percentiles, per-agent and per-model breakdowns, timeseries) and the run trace built from the event store.

## Architecture and flow diagrams

### Architecture

```mermaid
flowchart LR
  Caller["Caller (dashboard or API layer)"] --> Summary["summary in agentic/observability/metrics.py"]
  Caller --> Trace["trace in agentic/observability/metrics.py"]
  Summary --> DB["Database from agentic.core.db in agentic-core"]
  Trace --> DB
  DB --> Runs[("agent_runs table")]
  DB --> Events[("run_events table")]
  DB --> Tools[("tool_invocations table")]
  DB --> Policy[("policy_decisions table")]
  DB --> Approvals[("approvals table")]
  DB --> Agents[("agents table")]
  Trace --> Err["AppError 404 from agentic.core.errors"]
```

Source: [`docs/architecture.md`](docs/architecture.md)

### Request flow

```mermaid
sequenceDiagram
  participant C as "Caller"
  participant S as "summary"
  participant DB as "Database"
  C->>S: summary(db, tenant_id, window)
  S->>S: map window to interval default 24 hours
  S->>DB: runs grouped by status in window
  S->>DB: totals with p50 p95 tokens and cost
  S->>DB: tool_invocations count
  S->>DB: policy_decisions with deny count
  S->>DB: pending approvals count
  S->>DB: per agent runs and p95 latency
  S->>DB: per model model.call.completed events
  S->>DB: hourly run and failure series
  DB-->>S: rows for each query
  S->>S: compute success_rate and round values
  S-->>C: dict with KPIs by_agent by_model timeseries
```

Source: [`docs/request-flow.md`](docs/request-flow.md)

### Agentic flow

```mermaid
stateDiagram-v2
  state "Look up run trace id" as Lookup
  state "Load events ordered by seq" as Load
  state "Pair tool request with completion" as Pair
  state "Emit span for other event" as Emit
  state "Build span list" as Build
  [*] --> Lookup : trace run_id
  Lookup --> NotFound : no run row
  Lookup --> Load : run found
  Load --> Empty : no events
  Load --> Pair : next event is tool call
  Load --> Emit : next event is other kind
  Pair --> Load : open tool or close span
  Emit --> Load : append span
  Load --> Build : events exhausted
  Build --> [*] : run_id trace_id and spans
  Empty --> [*] : empty spans list
  NotFound --> [*] : AppError 404
```

Source: [`docs/agentic-flow.md`](docs/agentic-flow.md)

### MCP and agent invocations

```mermaid
sequenceDiagram
  participant C as "Caller"
  participant T as "trace"
  participant DB as "Database"
  C->>T: trace(db, tenant_id, run_id)
  T->>DB: SELECT trace_id FROM agent_runs
  T->>DB: SELECT events FROM run_events ordered by seq
  DB-->>T: tool.call.requested and tool.call.completed rows
  T->>T: open span at request and close at completion
  T->>T: map status succeeded to ok and denied to denied
  T-->>C: spans with name kind start_ms duration_ms status
```

Source: [`docs/mcp-agent-invocations.md`](docs/mcp-agent-invocations.md)

## Contents

| File | Purpose |
|---|---|
| `agentic/observability/metrics.py` | Operational views: run KPIs, cost by agent and model, and run traces. |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Install

This repo installs on its own, with `agentic-core` alongside it. Run from the monorepo root folder:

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

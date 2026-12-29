# ch11-agent-runtime-sdk

**Book chapter 11: Engineering a Production-Grade Agent Runtime.** Framework-neutral agent contracts (`AgentSpec`, `RunContext`, `AgentResult`, budgets, cancellation) and the run event store.

## Architecture and flow diagrams

### Architecture

```mermaid
flowchart LR
  Host["Host runtime (outside this chapter)"] --> Spec["AgentSpec and ToolSpec"]
  Host --> Ctx["RunContext with Usage and tools_called"]
  Host --> Result["AgentResult and validate_result"]
  Host --> State["RunState enum"]
  Ctx --> Emit["emit callback"]
  Emit --> ES["EventStore in events.py"]
  ES --> DB["Database from agentic-core"]
  DB --> Table["run_events table"]
  Consumer["Event consumer"] --> ES
```

Source: [`docs/architecture.md`](docs/architecture.md)

### Request flow

```mermaid
sequenceDiagram
  participant Host as "Host runtime (outside this chapter)"
  participant RC as "RunContext"
  participant ES as "EventStore"
  participant DB as "Database from agentic-core"
  participant Consumer as "Event consumer"
  Host->>RC: check_cancel()
  Host->>RC: check_budget(extra_tokens)
  Host->>RC: event(event_type, data)
  RC->>ES: emit callback with run_id and trace_id
  ES->>DB: INSERT INTO run_events
  Host->>RC: validate_result(AgentResult)
  Consumer->>ES: list(tenant_id, run_id, after)
  ES->>DB: SELECT seq and event_id WHERE seq greater than after
  DB-->>ES: rows
  ES-->>Consumer: envelopes with seq, event_type, data
```

Source: [`docs/request-flow.md`](docs/request-flow.md)

### Agentic flow

```mermaid
flowchart TD
  Start["Host step begins"] --> Cancel{"is_cancelled returns true?"}
  Cancel -- yes --> RunCancelled["raise RunCancelled"]
  Cancel -- no --> Budget{"total_tokens plus extra_tokens above token_budget?"}
  Budget -- yes --> Exceeded["raise BudgetExceeded"]
  Budget -- no --> Emit["event calls emit callback"]
  Emit --> Result["AgentResult built by host"]
  Result --> Valid{"validate_result checks answer and citations?"}
  Valid -- no --> ValueErr["raise ValueError"]
  Valid -- yes --> Stored["EventStore emit writes run_events row"]
  Stored --> Terminal{"event_type in TERMINAL set?"}
  Terminal -- yes --> Close["Stream ends for consumers"]
  Terminal -- no --> Start
```

Source: [`docs/agentic-flow.md`](docs/agentic-flow.md)

### MCP and agent invocations

```mermaid
sequenceDiagram
  participant Host as "Host agent loop (outside this chapter)"
  participant RC as "RunContext"
  participant TS as "ToolSpec"
  Host->>RC: check_cancel()
  Host->>RC: check_budget(extra_tokens)
  Host->>TS: read name, risk and required_permissions
  Note over Host,TS: risk in SIDE_EFFECT_RISKS marks a side effect
  Host->>RC: tools_called append (tool, risk, status)
```

Source: [`docs/mcp-agent-invocations.md`](docs/mcp-agent-invocations.md)

## Contents

| File | Purpose |
|---|---|
| `agentic/agent_sdk/contracts.py` | Framework-neutral Agent SDK contracts. |
| `agentic/agent_sdk/events.py` | Run event store: the event envelope (docs/architecture/api-conventions.md) persisted per run. |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Install

This repo installs on its own, with `agentic-core` alongside it. Run from the monorepo root folder:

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

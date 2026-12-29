# ch53-governance

**Book chapter 53: Risk Management, Compliance and Auditability.** Append-only audit log with keyset pagination and CSV export.

## Architecture and flow diagrams

### Architecture

```mermaid
flowchart LR
  Writers["Writers such as ToolGateway in chapter 42"] --> Record["AuditLog.record in agentic/governance/audit.py"]
  Readers["Readers such as admin or API layer"] --> List["AuditLog.list keyset page"]
  Readers --> Export["AuditLog.export_csv"]
  Record --> DB["Database from agentic.core.db in agentic-core"]
  List --> DB
  Export --> DB
  List --> Cursor["encode_cursor and decode_cursor in agentic.core.pagination"]
  DB --> Table[("audit_events table append only")]
  Export --> CSV["CSV text with header row"]
```

Source: [`docs/architecture.md`](docs/architecture.md)

### Request flow

```mermaid
sequenceDiagram
  participant W as "Writer"
  participant A as "AuditLog"
  participant DB as "Database and audit_events"
  participant R as "Reader"
  W->>A: record with tenant actor action resource trace and event
  A->>A: serialise event to JSON
  A->>DB: INSERT INTO audit_events
  DB-->>A: done
  R->>A: list tenant limit cursor
  A->>A: clamp limit to 1 through 200 and decode cursor
  A->>DB: SELECT newest first with limit plus one
  DB-->>A: rows
  A->>A: trim to page and encode next cursor if extra row
  A-->>R: items and next_cursor
```

Source: [`docs/request-flow.md`](docs/request-flow.md)

### Agentic flow

```mermaid
stateDiagram-v2
  state "Clamp limit" as Clamp
  state "Decode keyset cursor" as Cursor
  state "Query newest first" as Query
  state "Trim page and set next cursor" as Page
  state "Query up to 5000 rows" as ExportQuery
  state "Write CSV header and rows" as Csv
  [*] --> Clamp : list
  Clamp --> Cursor : cursor supplied
  Clamp --> Query : no cursor
  Cursor --> Query : created_at and id bound
  Query --> Page : rows fetched with limit plus one
  Page --> [*] : items and next_cursor
  [*] --> ExportQuery : export_csv
  ExportQuery --> Csv : rows fetched
  Csv --> [*] : CSV text returned
```

Source: [`docs/agentic-flow.md`](docs/agentic-flow.md)

### MCP and agent invocations

```mermaid
sequenceDiagram
  participant TG as "ToolGateway in chapter 42"
  participant A as "AuditLog.record"
  participant DB as "Database"
  TG->>A: record action tool.succeeded or tool.denied or tool.failed
  Note over TG,A: event carries version risk run_id decision and reasons
  A->>A: serialise event with json default str
  A->>DB: INSERT INTO audit_events with trace_id
  DB-->>A: committed
  A-->>TG: returns nothing
```

Source: [`docs/mcp-agent-invocations.md`](docs/mcp-agent-invocations.md)

## Contents

| File | Purpose |
|---|---|
| `agentic/governance/audit.py` | Audit log (security baseline: audit records for authentication, policy, tool and admin actions). |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Install

This repo installs on its own, with `agentic-core` alongside it. Run from the monorepo root folder:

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

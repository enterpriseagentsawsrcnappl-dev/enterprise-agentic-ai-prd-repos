# ch37-agent-memory

**Book chapter 37: Short-Term, Long-Term and Episodic Agent Memory.** Scoped, redacted and relevance-ranked agent memory with a retention purge.

## Architecture and flow diagrams

### Architecture

```mermaid
flowchart LR
  Caller["Caller (agent or API layer)"] --> MS["MemoryService in agentic/memory/service.py"]
  MS --> Redact["redact regex patterns for ID and email"]
  MS --> DB["Database from agentic.core.db in agentic-core"]
  MS --> Cursor["encode_cursor and decode_cursor in agentic.core.pagination"]
  MS --> Err["AppError in agentic.core.errors"]
  DB --> Settings[("tenant_settings table")]
  DB --> Records[("memory_records table")]
  Contracts["agentic/agent_sdk/contracts.py bundled copy of RunContext"] -.-> Caller
```

Source: [`docs/architecture.md`](docs/architecture.md)

### Request flow

```mermaid
sequenceDiagram
  participant C as "Caller"
  participant MS as "MemoryService"
  participant DB as "Database and Postgres"
  C->>MS: write(tenant, principal, memory_type, content, provenance, ttl)
  MS->>DB: fetch_one SELECT memory_enabled FROM tenant_settings
  DB-->>MS: row or None (None means enabled)
  MS->>MS: redact content and provenance
  MS->>DB: fetch_one INSERT INTO memory_records RETURNING columns
  DB-->>MS: inserted row
  MS-->>C: row
  C->>MS: recall(tenant, principal, agent_id, query, limit)
  MS->>DB: fetch_one tenant_settings check
  DB-->>MS: enabled flag
  MS->>DB: fetch_all rows for tenant and principal, unexpired, limit 200
  DB-->>MS: candidate rows
  MS->>MS: count query terms found in content and sort
  MS-->>C: top rows with relevance field
```

Source: [`docs/request-flow.md`](docs/request-flow.md)

### Agentic flow

```mermaid
stateDiagram-v2
  state "Validate memory type" as ValidateType
  state "Check tenant enabled" as CheckEnabled
  state "Redact and insert" as Insert
  state "Scoped query" as ScopeQuery
  state "Score by term overlap" as Score
  [*] --> ValidateType : write
  ValidateType --> Rejected : unknown type 422
  ValidateType --> CheckEnabled : known type
  CheckEnabled --> Rejected : disabled 403
  CheckEnabled --> Insert : enabled
  Insert --> [*] : row returned
  [*] --> ScopeQuery : recall
  ScopeQuery --> Empty : tenant disabled
  ScopeQuery --> Score : rows found
  Score --> [*] : top limit by relevance
  [*] --> Purge : purge_expired or delete_principal
  Purge --> [*] : rows deleted
  Rejected --> [*]
  Empty --> [*]
```

Source: [`docs/agentic-flow.md`](docs/agentic-flow.md)

### MCP and agent invocations

```mermaid
sequenceDiagram
  participant Caller as "Caller without MCP"
  participant MS as "MemoryService"
  participant DB as "Database"
  Caller->>MS: write with principal_id and agent_id
  MS->>DB: check tenant_settings memory_enabled
  alt memory disabled
    MS-->>Caller: AppError 403 MEMORY_DISABLED
  else memory enabled
    MS->>DB: INSERT memory_records with redacted content
    MS-->>Caller: stored row
  end
  Caller->>MS: recall with principal_id and query
  MS->>DB: check tenant_settings memory_enabled
  MS->>DB: SELECT rows scoped by tenant and principal
  MS-->>Caller: scored rows or empty list
```

Source: [`docs/mcp-agent-invocations.md`](docs/mcp-agent-invocations.md)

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

This repo installs on its own, with `agentic-core` alongside it. Run from the monorepo root folder:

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

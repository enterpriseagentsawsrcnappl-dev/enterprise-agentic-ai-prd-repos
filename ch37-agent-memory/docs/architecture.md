# Agent memory architecture
The MemoryService is the only class in this repo. It sits between its caller and one Postgres table pair, and it applies tenant settings, redaction, expiry and scoping on every call. Shared helpers come from agentic-core, and the contracts module is a bundled copy.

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

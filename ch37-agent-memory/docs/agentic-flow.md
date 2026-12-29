# Main control flow of the governed memory service (library, not an agent)
MemoryService is a library class with no agent loop, so this diagram shows the control flow of its write, recall and purge methods. Each path ends at a guard (type check, tenant switch, expiry) or at a store call. The diagram is taken from the methods in agentic/memory/service.py.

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

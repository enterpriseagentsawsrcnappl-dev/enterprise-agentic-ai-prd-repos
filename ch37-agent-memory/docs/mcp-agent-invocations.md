# Agent memory calls without MCP or a tool registry
This chapter has no MCP client, tool registry or agent loop, so the diagram shows the closest call path: a caller that writes and recalls memory directly through MemoryService. The guards are the tenant memory switch and the principal and agent scope, which the code applies inside the service rather than through a policy engine.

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

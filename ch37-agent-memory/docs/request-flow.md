# Memory write and recall request flow
This repo has no API routes, so this diagram follows the service calls a caller makes. It shows one write with redaction and one recall that is scoped by tenant and principal and ranked by token overlap. Each store call goes through the Database helper to the two tables.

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

# Audit write and page request flow
This repo has no API routes, so the diagram follows a writer that records an event and a reader that fetches the next page. The write is a single insert with a JSON payload, and reads use a keyset cursor on created_at and id. The page response carries next_cursor only when more rows exist.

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

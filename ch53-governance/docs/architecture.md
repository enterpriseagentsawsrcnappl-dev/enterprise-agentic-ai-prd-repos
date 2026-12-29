# Audit log architecture
AuditLog is the single class in this repo and wraps the audit_events table through the Database helper from agentic-core. The application can only insert and read, with keyset pagination for pages and a capped CSV export. Cursor helpers come from agentic-core, and the callers that write events are other chapters.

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

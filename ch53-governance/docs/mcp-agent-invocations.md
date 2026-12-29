# Audit records written by tool calls without MCP in this chapter
This chapter has no MCP client, tool registry or agent loop, so the diagram shows the closest call path: the ToolGateway in chapter 42 calls AuditLog.record after every tool outcome, with action set to tool followed by the status. This module itself performs no policy or approval check; the decision is passed in as data inside the event.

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

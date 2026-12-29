# Tool events in the run trace without MCP or a tool registry
This chapter has no MCP client, tool registry or agent loop, so the diagram shows the closest call path: trace reads the tool.call.requested and tool.call.completed events that the ToolGateway in chapter 42 emits through RunContext.event and that are stored in run_events. The trace pairs each request with its completion and maps the outcome status to ok, denied or error, with no policy check of its own.

```mermaid
sequenceDiagram
  participant C as "Caller"
  participant T as "trace"
  participant DB as "Database"
  C->>T: trace(db, tenant_id, run_id)
  T->>DB: SELECT trace_id FROM agent_runs
  T->>DB: SELECT events FROM run_events ordered by seq
  DB-->>T: tool.call.requested and tool.call.completed rows
  T->>T: open span at request and close at completion
  T->>T: map status succeeded to ok and denied to denied
  T-->>C: spans with name kind start_ms duration_ms status
```

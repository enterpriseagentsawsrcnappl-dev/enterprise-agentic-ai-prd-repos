# Request flow for run events through the SDK contracts and event store

This chapter has no HTTP API, so this sequence shows the closest request path: a host run emits events through RunContext into EventStore, and a consumer reads them back with a sequence cursor. Guards such as check_cancel and check_budget run before each step. The consumer resumes from the last seq it received, so a dropped stream loses no events.

```mermaid
sequenceDiagram
  participant Host as "Host runtime (outside this chapter)"
  participant RC as "RunContext"
  participant ES as "EventStore"
  participant DB as "Database from agentic-core"
  participant Consumer as "Event consumer"
  Host->>RC: check_cancel()
  Host->>RC: check_budget(extra_tokens)
  Host->>RC: event(event_type, data)
  RC->>ES: emit callback with run_id and trace_id
  ES->>DB: INSERT INTO run_events
  Host->>RC: validate_result(AgentResult)
  Consumer->>ES: list(tenant_id, run_id, after)
  ES->>DB: SELECT seq and event_id WHERE seq greater than after
  DB-->>ES: rows
  ES-->>Consumer: envelopes with seq, event_type, data
```

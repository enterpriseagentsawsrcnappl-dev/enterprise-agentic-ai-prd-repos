# Operations summary request flow
This repo has no API routes, so the diagram follows one call to summary for a time window. The function runs a fixed set of tenant-scoped queries against the system-of-record tables and assembles them into one dictionary. The response is that dictionary, which a caller would serialise.

```mermaid
sequenceDiagram
  participant C as "Caller"
  participant S as "summary"
  participant DB as "Database"
  C->>S: summary(db, tenant_id, window)
  S->>S: map window to interval default 24 hours
  S->>DB: runs grouped by status in window
  S->>DB: totals with p50 p95 tokens and cost
  S->>DB: tool_invocations count
  S->>DB: policy_decisions with deny count
  S->>DB: pending approvals count
  S->>DB: per agent runs and p95 latency
  S->>DB: per model model.call.completed events
  S->>DB: hourly run and failure series
  DB-->>S: rows for each query
  S->>S: compute success_rate and round values
  S-->>C: dict with KPIs by_agent by_model timeseries
```

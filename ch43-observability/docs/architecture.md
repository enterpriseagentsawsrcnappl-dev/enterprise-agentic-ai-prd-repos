# Observability views architecture
The module has two read-only entry points, summary and trace, that query the system-of-record tables through the Database helper from agentic-core. Every query is filtered by tenant, so the dashboard numbers reconcile with the audit trail. No cache, exporter or collector is part of this repo.

```mermaid
flowchart LR
  Caller["Caller (dashboard or API layer)"] --> Summary["summary in agentic/observability/metrics.py"]
  Caller --> Trace["trace in agentic/observability/metrics.py"]
  Summary --> DB["Database from agentic.core.db in agentic-core"]
  Trace --> DB
  DB --> Runs[("agent_runs table")]
  DB --> Events[("run_events table")]
  DB --> Tools[("tool_invocations table")]
  DB --> Policy[("policy_decisions table")]
  DB --> Approvals[("approvals table")]
  DB --> Agents[("agents table")]
  Trace --> Err["AppError 404 from agentic.core.errors"]
```

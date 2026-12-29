# Architecture of the agent SDK contracts and run event store

This diagram shows the framework-neutral contracts in `agentic/agent_sdk/contracts.py` and the per-run event store in `agentic/agent_sdk/events.py`. The host runtime, which is outside this chapter, builds a RunContext and passes it to the agent code. Events emitted through the context are persisted by EventStore into the run_events table through the Database class from the shared agentic-core package.

```mermaid
flowchart LR
  Host["Host runtime (outside this chapter)"] --> Spec["AgentSpec and ToolSpec"]
  Host --> Ctx["RunContext with Usage and tools_called"]
  Host --> Result["AgentResult and validate_result"]
  Host --> State["RunState enum"]
  Ctx --> Emit["emit callback"]
  Emit --> ES["EventStore in events.py"]
  ES --> DB["Database from agentic-core"]
  DB --> Table["run_events table"]
  Consumer["Event consumer"] --> ES
```

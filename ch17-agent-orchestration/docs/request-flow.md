# Request flow of one knowledge run through the agent runtime

This chapter has no HTTP routes, so the sequence starts at a host API that calls AgentRuntime.submit for a queued run. The worker loads the run, builds a RunContext from the user's roles, and runs the LangGraph knowledge graph with a PostgreSQL checkpointer. The graph retrieves through the ToolGateway, answers through the LLMGateway, verifies grounding and stores an episode, and the final output is written back to the run.

```mermaid
sequenceDiagram
  participant Host as "Host API (outside this chapter)"
  participant RT as "AgentRuntime"
  participant DB as "PostgreSQL"
  participant G as "knowledge graph nodes"
  participant TG as "ToolGateway"
  participant LLM as "LLMGateway"
  Host->>RT: submit(run_id)
  RT->>DB: load agent_runs, agents, users
  RT->>DB: read tenant_settings token budget
  RT->>DB: UPDATE status running
  RT->>G: graph.invoke with thread_id run_id
  G->>DB: recall memory_records if enabled
  G->>TG: invoke knowledge.search per collection
  TG-->>G: hits with citations
  G->>LLM: invoke cited answer prompt
  LLM-->>G: answer text
  G->>G: verify_grounding
  G->>DB: write episodic memory when grounded
  G-->>RT: output in graph state
  RT->>DB: UPDATE status succeeded and output
  RT->>DB: INSERT run.succeeded into run_events
  Host->>DB: GET events after cursor, read run output
```

# Request flow of one agent run

This sequence follows `POST /v1/agents/{agent_id}/runs` from authentication to the streamed result. The route returns 202 at once and the run executes on the runtime's worker pool, where each knowledge lookup is a tool call and each answer is checked for grounding before the terminal event. The client follows the run through the server-sent events endpoint.

```mermaid
sequenceDiagram
  participant C as "Client"
  participant API as "FastAPI routes and deps"
  participant DB as "PostgreSQL"
  participant RT as "AgentRuntime worker"
  participant G as "LangGraph template graph"
  participant GW as "ToolGateway"
  participant K as "KnowledgeService"
  participant L as "LLMGateway"
  C->>API: POST agents id runs with Idempotency-Key
  API->>API: current_principal and require runs create
  API->>DB: insert agent_runs status queued
  API->>RT: submit run_id
  API-->>C: 202 RunOut
  RT->>DB: status running
  RT->>G: invoke with thread_id run_id
  G->>GW: invoke knowledge.search
  GW->>K: search via in-process transport
  K-->>GW: hits with citations
  GW-->>G: ToolOutcome succeeded
  G->>L: invoke cited answer from untrusted_context
  L-->>G: answer text
  G->>G: verify grounding then remember
  RT->>DB: status succeeded with output and usage
  C->>API: GET runs id events stream
  API-->>C: SSE frames until terminal event
```

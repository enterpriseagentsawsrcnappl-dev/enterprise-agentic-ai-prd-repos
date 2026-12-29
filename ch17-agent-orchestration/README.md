# ch17-agent-orchestration

**Book chapter 17: Multi-Agent Orchestration with Strands and LangGraph.** Agent hub: LangGraph agents (research, knowledge assistant), the runtime that runs them, the Strands adapter and approvals.

## Architecture and flow diagrams

### Architecture

```mermaid
flowchart LR
  Host["Host API caller (outside this chapter)"] --> RT["AgentRuntime in runtime.py"]
  RT --> Reg["TEMPLATES in agents registry"]
  Reg --> RA["research_agent build_graph"]
  Reg --> KA["knowledge_assistant build_graph"]
  RT --> SA["run_knowledge_with_strands in strands_adapter.py"]
  SA --> SM["OfflineStrandsModel local stand-in or OpenAIModel"]
  RA --> Deps["AgentDeps in common.py"]
  KA --> Deps
  SA --> Deps
  Deps --> TG["ToolGateway in tool_gateway.py"]
  Deps --> LLM["LLMGateway in gateway.py"]
  Deps --> Mem["MemoryService in memory service.py"]
  Deps --> Appr["ApprovalService in hub approvals.py"]
  TG --> Reg2["ToolRegistry and PolicyDecisionPoint"]
  TG --> Knw["KnowledgeService search"]
  LLM --> Off["OfflineChatModel local stand-in"]
  LLM --> Az["Azure OpenAI chat deployment"]
  RT --> PG[("PostgreSQL agent_runs, checkpoints, run_events")]
  Mem --> PG
  Appr --> PG
  Knw --> PG
```

Source: [`docs/architecture.md`](docs/architecture.md)

### Request flow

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

Source: [`docs/request-flow.md`](docs/request-flow.md)

### Agentic flow

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> running : worker runs _execute
  state running {
    [*] --> recall
    recall --> retrieve
    retrieve --> answer
    answer --> verify
    verify --> remember
    remember --> [*]
  }
  running --> waiting_approval : gate interrupt in workflow template
  waiting_approval --> running : resume with decision
  running --> succeeded : graph returns output
  running --> failed : AppError or BudgetExceeded or worker crash
  running --> cancelled : RunCancelled
  succeeded --> [*]
  failed --> [*]
  cancelled --> [*]
```

Source: [`docs/agentic-flow.md`](docs/agentic-flow.md)

### MCP and agent invocations

```mermaid
sequenceDiagram
  participant Node as "retrieve in common.py"
  participant TG as "ToolGateway"
  participant Reg as "ToolRegistry"
  participant PDP as "PolicyDecisionPoint OPA"
  participant TP as "InProcessTransport"
  participant KS as "knowledge_search via bound KnowledgeService"
  participant DB as "tool_invocations and audit"
  Node->>TG: invoke knowledge.search with collection_id, query, top_k
  TG->>Reg: get effective tool for tenant
  TG->>TG: validate arguments with input_schema
  TG->>PDP: decide tool.invoke with approved false
  PDP-->>TG: allow
  TG->>TP: call with tenant context injected
  TP->>KS: search under timeout
  KS-->>TP: hits
  TP-->>TG: output
  TG->>TG: validate output size and schema
  TG->>DB: INSERT tool_invocations and audit record
  TG-->>Node: ToolOutcome succeeded with hits
  Node->>Node: merge hits and emit knowledge.retrieved
```

Source: [`docs/mcp-agent-invocations.md`](docs/mcp-agent-invocations.md)

## Contents

| File | Purpose |
|---|---|
| `agentic/agents/common.py` | Shared building blocks for the agent templates (used by LangGraph graphs and the Strands adapter). |
| `agentic/agents/knowledge_assistant.py` | Enterprise knowledge assistant (reference app 3), implemented as a LangGraph StateGraph. |
| `agentic/agents/registry.py` | Agent template registry: maps a template name to its LangGraph builder and default configuration. |
| `agentic/agents/research_agent.py` | Research assistant (reference app 1), implemented as a LangGraph StateGraph. |
| `agentic/hub/approvals.py` | Human approval tasks: created by a graph gate, decided by an authorised human, expiring. |
| `agentic/runtime/runtime.py` | Agent runtime: executes runs, pauses for approval, resumes, cancels. |
| `agentic/runtime/strands_adapter.py` | Strands Agents adapter. |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Bundled from other chapters

These modules are copies of the owning repo's files, so this repo runs without it. Coverage omits them: they are tested in the owning repo. Update a copy when the owner changes.

| File | Owned by |
|---|---|
| `agentic/agent_sdk/contracts.py` | `ch11-agent-runtime-sdk` |
| `agentic/agent_sdk/events.py` | `ch11-agent-runtime-sdk` |
| `agentic/embeddings/embeddings.py` | `ch38-embeddings-vector` |
| `agentic/governance/audit.py` | `ch53-governance` |
| `agentic/identity/rbac.py` | `ch32-identity` |
| `agentic/knowledge/ingestion/parsers.py` | `ch24-knowledge-rag` |
| `agentic/knowledge/ingestion/preprocess.py` | `ch24-knowledge-rag` |
| `agentic/knowledge/service.py` | `ch24-knowledge-rag` |
| `agentic/llm/gateway.py` | `ch12-llm-gateway` |
| `agentic/llm/offline.py` | `ch12-llm-gateway` |
| `agentic/mcp/registry.py` | `ch13-mcp-tool-registry` |
| `agentic/mcp/tool_gateway.py` | `ch13-mcp-tool-registry` |
| `agentic/mcp/transports.py` | `ch13-mcp-tool-registry` |
| `agentic/memory/service.py` | `ch37-agent-memory` |
| `agentic/policy/pdp.py` | `ch33-policy` |

## Third-party dependencies (pinned)

- `beautifulsoup4==4.15.0`
- `httpx==0.29.0`
- `jsonschema==4.26.0`
- `langchain-core==1.9.7`
- `langchain-openai==1.8.11`
- `langgraph-checkpoint-postgres==3.3.0`
- `langgraph==1.3.6`
- `mcp==1.30.0`
- `openai==3.76.1`
- `psycopg[binary]==3.3.11`
- `pyjwt==2.15.1`
- `pypdf==7.4.2`
- `python-docx==1.2.0`
- `redis==8.2.1`
- `strands-agents==1.71.0`

## Install

This repo installs on its own, with `agentic-core` alongside it. Run from the monorepo root folder:

```bash
pip install -e agentic-core
pip install -e ch17-agent-orchestration
```

## Tests

82 unit tests in `tests/unit/`.

```bash
cd ch17-agent-orchestration
pytest tests/unit
pytest tests/unit --cov=agentic --cov-report=term-missing   # line coverage
```

## Namespace

Python namespace `agentic.*` (PEP 420). This repo ships the modules under its own `agentic/` subpackage, plus the bundled copies listed above.

# ch20-workflows

**Book chapter 20: Enterprise Multi-Agent Workflows, Resilience and Security.** Approval-gated workflow agent, registered by the host with `register_template()`.

## Architecture and flow diagrams

### Architecture

```mermaid
flowchart LR
  Host["Host application (outside this chapter)"] --> Reg["register_template in agents registry"]
  Host --> Api["approval decision API (outside this chapter)"]
  Reg --> WA["workflow_agent build_graph"]
  WA --> Deps["AgentDeps in common.py"]
  Deps --> TG["ToolGateway in tool_gateway.py"]
  Deps --> AP["ApprovalService in hub approvals.py"]
  Deps --> LLM["LLMGateway in gateway.py"]
  Deps --> Mem["MemoryService in memory service.py"]
  TG --> Reg2["ToolRegistry and PolicyDecisionPoint"]
  TG --> TP["transport_for in transports.py"]
  TP --> Tools["ticket tool functions host-provided"]
  TG --> Audit["AuditLog in audit.py"]
  AP --> PG[("PostgreSQL approvals table")]
  Api --> AP
  Host --> CP["PostgresSaver checkpointer (host-provided)"]
  CP --> WA
  LLM --> Off["OfflineChatModel local stand-in"]
```

Source: [`docs/architecture.md`](docs/architecture.md)

### Request flow

```mermaid
sequenceDiagram
  participant Host as "Host API (outside this chapter)"
  participant WG as "workflow graph"
  participant TG as "ToolGateway"
  participant AP as "ApprovalService"
  participant LLM as "LLMGateway"
  Host->>WG: invoke with message and thread_id run_id
  WG->>TG: invoke tickets.search with approved false
  TG-->>WG: ToolOutcome with tickets
  WG->>WG: plan action from intent
  alt no action needed
    WG->>LLM: summarize facts
  else side-effecting action
    WG->>AP: get_or_create by gate_key
    alt approval still pending
      AP-->>WG: pending row created
      WG-->>Host: graph paused with interrupt and waiting_approval
      Host->>AP: decide approve or reject
      Host->>WG: resume with decision
    end
    WG->>TG: invoke action tool with approved true when approved
    TG-->>WG: ToolOutcome or rejected result
    WG->>LLM: summarize facts
  end
  WG->>WG: remember_episode and build output
  WG-->>Host: answer, citations, action, approval
```

Source: [`docs/request-flow.md`](docs/request-flow.md)

### Agentic flow

```mermaid
stateDiagram-v2
  [*] --> classify
  classify --> lookup
  lookup --> plan
  plan --> approval_gate : action present
  plan --> summarize : no action
  approval_gate --> Paused : pending row and interrupt
  Paused --> approval_gate : resumed after decision
  approval_gate --> execute : action present
  approval_gate --> summarize : no action
  execute --> summarize : approved runs tool or rejected result
  summarize --> [*]
```

Source: [`docs/agentic-flow.md`](docs/agentic-flow.md)

### MCP and agent invocations

```mermaid
sequenceDiagram
  participant WG as "workflow graph"
  participant TG as "ToolGateway"
  participant PDP as "PolicyDecisionPoint OPA"
  participant TP as "InProcessTransport"
  participant AP as "ApprovalService"
  WG->>TG: invoke tickets.search with approved false
  TG->>PDP: decide tool.invoke
  PDP-->>TG: allow
  TG->>TP: call ticket function
  TP-->>TG: output
  TG-->>WG: ToolOutcome succeeded
  WG->>AP: get_or_create gate for tickets.create
  AP-->>WG: approval row with status
  alt status is approved
    WG->>TG: invoke tickets.create with approved true
    TG->>PDP: decide tool.invoke with approved true
    alt policy reasons only approval_required
      TG-->>WG: ToolOutcome approval_required
    else allow
      TG->>TP: call ticket function
      TG-->>WG: ToolOutcome succeeded
    end
  else pending, rejected or expired
    WG->>WG: execute returns rejected result, no tool call
  end
```

Source: [`docs/mcp-agent-invocations.md`](docs/mcp-agent-invocations.md)

## Contents

| File | Purpose |
|---|---|
| `agentic/workflows/workflow_agent.py` | Enterprise workflow agent (reference app 2), implemented as a LangGraph StateGraph. |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Bundled from other chapters

These modules are copies of the owning repo's files, so this repo runs without it. Coverage omits them: they are tested in the owning repo. Update a copy when the owner changes.

| File | Owned by |
|---|---|
| `agentic/agent_sdk/contracts.py` | `ch11-agent-runtime-sdk` |
| `agentic/agents/common.py` | `ch17-agent-orchestration` |
| `agentic/agents/knowledge_assistant.py` | `ch17-agent-orchestration` |
| `agentic/agents/registry.py` | `ch17-agent-orchestration` |
| `agentic/agents/research_agent.py` | `ch17-agent-orchestration` |
| `agentic/embeddings/embeddings.py` | `ch38-embeddings-vector` |
| `agentic/governance/audit.py` | `ch53-governance` |
| `agentic/hub/approvals.py` | `ch17-agent-orchestration` |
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
pip install -e ch20-workflows
```

## Tests

34 unit tests in `tests/unit/`.

```bash
cd ch20-workflows
pytest tests/unit
pytest tests/unit --cov=agentic --cov-report=term-missing   # line coverage
```

## Namespace

Python namespace `agentic.*` (PEP 420). This repo ships the modules under its own `agentic/` subpackage, plus the bundled copies listed above.

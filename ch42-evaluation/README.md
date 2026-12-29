# ch42-evaluation

**Book chapter 42: Agent Evaluation, Benchmarking and Quality Engineering.** Golden-set evaluation harness: scoring, the quality gate and the evaluation datasets.

## Architecture and flow diagrams

### Architecture

```mermaid
flowchart TD
  Datasets[("evals/datasets JSON suites")] --> Harness["run_suite and load_suites in agentic/evaluation/harness.py"]
  Harness --> Templates["TEMPLATES registry in agentic/agents/registry.py"]
  Templates --> Graphs["LangGraph templates research, knowledge and workflow"]
  Graphs --> Common["agents/common.py retrieve recall verify_grounding"]
  Graphs --> LLM["LLMGateway in agentic/llm/gateway.py"]
  LLM --> Offline["OfflineChatModel local stand-in"]
  LLM --> AzureChat["AzureChatOpenAI when configured"]
  Common --> Gateway["ToolGateway in agentic/mcp/tool_gateway.py"]
  Gateway --> Registry["ToolRegistry from mcp_servers manifest"]
  Gateway --> PDP["OpaPolicyDecisionPoint over HTTP"]
  Gateway --> Transport["InProcessTransport in agentic/mcp/transports.py"]
  Gateway --> Audit["AuditLog in agentic/governance/audit.py"]
  Graphs --> Checkpoint["MemorySaver local stand-in for Postgres checkpoints"]
  Harness --> Pending["_PendingApprovals local stand-in for ApprovalService"]
  Graphs --> Memory["MemoryService from agentic/memory/service.py"]
```

Source: [`docs/architecture.md`](docs/architecture.md)

### Request flow

```mermaid
sequenceDiagram
  participant H as "run_suite harness"
  participant G as "Template graph"
  participant TG as "ToolGateway"
  participant OPA as "OPA policy decision point"
  participant T as "In-process tool module"
  participant DB as "Database and audit log"
  participant L as "LLMGateway"
  H->>G: invoke with question and in-memory checkpointer
  G->>TG: invoke knowledge.search with query and collection
  TG->>TG: registry lookup and JSON Schema check
  TG->>OPA: decide tool.invoke input
  OPA-->>TG: allow or deny with reasons
  TG->>DB: insert policy_decisions row
  TG->>T: call function from manifest module with timeout
  T-->>TG: hits
  TG->>DB: insert tool_invocations and audit event
  TG-->>G: ToolOutcome succeeded with hits
  G->>L: invoke with untrusted_context blocks
  L-->>G: cited answer from offline or Azure model
  G-->>H: output with answer citations grounded
  H->>H: score five metrics and gate case
```

Source: [`docs/request-flow.md`](docs/request-flow.md)

### Agentic flow

```mermaid
stateDiagram-v2
  state "Load JSON suites and hash version" as Load
  state "Build run context and spec" as Ctx
  state "Invoke template graph" as Invoke
  state "Paused at approval gate" as Paused
  state "Read graph output" as Output
  state "Score five metrics" as Score
  state "Aggregate and apply gate" as Gate
  [*] --> Load : load_suites
  Load --> Ctx : each case in suite
  Ctx --> Invoke : pending approvals stub installed
  Invoke --> Paused : next state not empty
  Invoke --> Output : graph finished
  Paused --> Score : output set to approval required
  Output --> Score : output or empty default
  Score --> Ctx : more cases
  Score --> Gate : no cases left
  Gate --> [*] : gate_passed true or false
```

Source: [`docs/agentic-flow.md`](docs/agentic-flow.md)

### MCP and agent invocations

```mermaid
sequenceDiagram
  participant A as "Agent graph node"
  participant TG as "ToolGateway"
  participant R as "ToolRegistry"
  participant P as "OPA policy decision point"
  participant X as "InProcessTransport"
  participant AP as "Pending approvals stub"
  A->>TG: invoke tickets.search or knowledge.search
  TG->>R: get tool for tenant
  R-->>TG: manifest entry with enabled flag
  TG->>TG: validate arguments against input schema
  TG->>P: decide tool.invoke with approved flag false
  P-->>TG: allow or deny with reasons
  alt allowed
    TG->>X: call manifest function with timeout
    X-->>TG: output checked for size and output schema
    TG-->>A: succeeded outcome
  else only reason approval_required
    TG-->>A: approval_required outcome
  else denied
    TG-->>A: denied outcome
  end
  A->>AP: approval_gate get_or_create for create or notify
  AP-->>A: status pending so graph interrupts
  Note over A,AP: Harness stops here and no write runs
```

Source: [`docs/mcp-agent-invocations.md`](docs/mcp-agent-invocations.md)

## Contents

| File | Purpose |
|---|---|
| `agentic/evaluation/harness.py` | Evaluation and release gates. |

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
| `agentic/workflows/workflow_agent.py` | `ch20-workflows` |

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
pip install -e ch42-evaluation
```

## Tests

21 unit tests in `tests/unit/`.

```bash
cd ch42-evaluation
pytest tests/unit
pytest tests/unit --cov=agentic --cov-report=term-missing   # line coverage
```

## Namespace

Python namespace `agentic.*` (PEP 420). This repo ships the modules under its own `agentic/` subpackage, plus the bundled copies listed above.

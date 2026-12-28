# ch17-agent-orchestration

**Book chapter 17: Multi-Agent Orchestration with Strands and LangGraph.** Agent hub: LangGraph agents (research, knowledge assistant), the runtime that runs them, the Strands adapter and approvals.

## Contents

| File | Purpose |
|---|---|
| `agentic/agents/common.py` | Shared building blocks for the agent templates (used by LangGraph graphs and the Strands adapter). |
| `agentic/agents/knowledge_assistant.py` | Enterprise knowledge assistant, implemented as a LangGraph StateGraph. |
| `agentic/agents/registry.py` | Agent template registry: maps a template name to its LangGraph builder and default configuration. |
| `agentic/agents/research_agent.py` | Research assistant, implemented as a LangGraph StateGraph. |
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

This repo installs on its own, with `agentic-core` alongside it. Run from the `prd-repos` folder:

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

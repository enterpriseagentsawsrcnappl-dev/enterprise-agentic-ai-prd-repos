# ch26-platform-api

**Book chapter 26: Enterprise Agentic AI Platform Architecture on AWS.** FastAPI control plane: routes, schemas, dependencies, the composition root, schema migrations and demo seed data. It is the host for the whole platform.

## Contents

| File | Purpose |
|---|---|
| `agentic/platform/api/deps.py` | FastAPI dependencies: authentication, permission gates, tenant rate limits and idempotency. |
| `agentic/platform/api/main.py` | FastAPI application: Enterprise Agentic AI Platform API. |
| `agentic/platform/api/routes/agents.py` | Agent catalogue, lifecycle (draft -> pending_approval -> active), runs, and human approvals. |
| `agentic/platform/api/routes/connectors.py` | Enterprise connectors: configure, test, enable, disable and sync. Plus the public sample feed. |
| `agentic/platform/api/routes/evaluations.py` | Evaluation suites and release gates. |
| `agentic/platform/api/routes/governance.py` | Tenant administration and quotas, usage, audit and governance export, and observability views. |
| `agentic/platform/api/routes/knowledge.py` | Knowledge collections, the ingestion pipeline (upload), tombstoning, hybrid search and batch embeddings. |
| `agentic/platform/api/routes/memory.py` | Agent memory API: list, add semantic facts, export, erase, and tenant on/off switch. |
| `agentic/platform/api/routes/platform.py` | Health, build metadata, identity and reference applications. |
| `agentic/platform/api/routes/tools.py` | MCP tool registry, direct tool invocation, and policy simulation and decisions. |
| `agentic/platform/api/schemas.py` | Public request and response schemas. They generate the OpenAPI 3.1 document served at /openapi.json and /docs. |
| `agentic/platform/bootstrap.py` | Idempotent demo seed: tenants, users, collections, sample documents, published agents and a connector. |
| `agentic/platform/container.py` | Service container: builds every long-lived component once per process. |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Bundled from other chapters

These modules are copies of the owning repo's files, so this repo runs without it. Coverage omits them: they are tested in the owning repo. Update a copy when the owner changes.

| File | Owned by |
|---|---|
| `agentic/agent_sdk/contracts.py` | `ch11-agent-runtime-sdk` |
| `agentic/agent_sdk/events.py` | `ch11-agent-runtime-sdk` |
| `agentic/agents/common.py` | `ch17-agent-orchestration` |
| `agentic/agents/knowledge_assistant.py` | `ch17-agent-orchestration` |
| `agentic/agents/registry.py` | `ch17-agent-orchestration` |
| `agentic/agents/research_agent.py` | `ch17-agent-orchestration` |
| `agentic/connectors/http_json.py` | `ch21-connectors` |
| `agentic/embeddings/embeddings.py` | `ch38-embeddings-vector` |
| `agentic/evaluation/harness.py` | `ch42-evaluation` |
| `agentic/governance/audit.py` | `ch53-governance` |
| `agentic/hub/approvals.py` | `ch17-agent-orchestration` |
| `agentic/identity/auth.py` | `ch32-identity` |
| `agentic/identity/ratelimit.py` | `ch32-identity` |
| `agentic/identity/rbac.py` | `ch32-identity` |
| `agentic/knowledge/ingestion/parsers.py` | `ch24-knowledge-rag` |
| `agentic/knowledge/ingestion/preprocess.py` | `ch24-knowledge-rag` |
| `agentic/knowledge/service.py` | `ch24-knowledge-rag` |
| `agentic/llm/gateway.py` | `ch12-llm-gateway` |
| `agentic/llm/offline.py` | `ch12-llm-gateway` |
| `agentic/mcp/registry.py` | `ch13-mcp-tool-registry` |
| `agentic/mcp/servers/knowledge_server.py` | `ch13-mcp-tool-registry` |
| `agentic/mcp/tool_gateway.py` | `ch13-mcp-tool-registry` |
| `agentic/mcp/transports.py` | `ch13-mcp-tool-registry` |
| `agentic/memory/service.py` | `ch37-agent-memory` |
| `agentic/observability/metrics.py` | `ch43-observability` |
| `agentic/policy/pdp.py` | `ch33-policy` |
| `agentic/reference/catalog.py` | `ch57-reference-apps` |
| `agentic/runtime/runtime.py` | `ch17-agent-orchestration` |
| `agentic/runtime/strands_adapter.py` | `ch17-agent-orchestration` |
| `agentic/workflows/workflow_agent.py` | `ch20-workflows` |

## Third-party dependencies (pinned)

- `beautifulsoup4==4.15.0`
- `fastapi==0.169.0`
- `httpx==0.29.0`
- `jsonschema==4.26.0`
- `langchain-core==1.9.7`
- `langchain-openai==1.8.11`
- `langgraph-checkpoint-postgres==3.3.0`
- `langgraph==1.3.6`
- `mcp==1.30.0`
- `openai==3.76.1`
- `psycopg[binary]==3.3.11`
- `pydantic==2.14.4`
- `pyjwt==2.15.1`
- `pypdf==7.4.2`
- `python-docx==1.2.0`
- `redis==8.2.1`
- `strands-agents==1.71.0`

## Install

This repo installs on its own, with `agentic-core` alongside it. Run from the `prd-repos` folder:

```bash
pip install -e agentic-core
pip install -e ch26-platform-api
```

## Tests

234 unit tests in `tests/unit/`.

```bash
cd ch26-platform-api
pytest tests/unit
pytest tests/unit --cov=agentic --cov-report=term-missing   # line coverage
```

## Namespace

Python namespace `agentic.*` (PEP 420). This repo ships the modules under its own `agentic/` subpackage, plus the bundled copies listed above.

## Run with Docker Compose

Run from the `prd-repos` folder. The compose file starts Postgres 16 with pgvector, Redis, OPA, the API and the UI:

```bash
docker compose up --build
```

Host ports: API `28000`, UI `25173`, Postgres `25432`, Redis `26379`, OPA `28181`. Postgres applies the files in `database/migrations` on first start. `DEMO_SEED=true` loads the demo tenant and users. The demo password is a documented local credential; change it before any other use.

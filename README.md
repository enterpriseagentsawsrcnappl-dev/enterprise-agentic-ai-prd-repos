# Agentic AI platform repositories

One repository per book chapter, plus `agentic-core` for shared code.
Each chapter repo is independent. Its only shared package is `agentic-core`. Where a repo runs chapter code from another repo, that code is bundled (copied) into it, and the repo's README lists each copy with its owner.
Each folder is a standalone git repository with its own `pyproject.toml`, tests and
README. The chapter numbers follow the book's 60-chapter contents.

| Repo | Chapter | Summary |
|---|---|---|
| `agentic-core` | shared | Config, database access, error envelope, observability primitives, pagination |
| `ch11-agent-runtime-sdk` | 11 | Agent contracts (`AgentSpec`, `RunContext`, `AgentResult`) and the run event store |
| `ch12-llm-gateway` | 12 | LLM gateway: routing by data classification, retries, fallback, budgets |
| `ch13-mcp-tool-registry` | 13 | MCP tool registry, gateway and transports, FastMCP servers, manifest |
| `ch17-agent-orchestration` | 17 | Agent hub: LangGraph agents, runtime, Strands adapter, approvals |
| `ch20-workflows` | 20 | Approval-gated workflow agent, registered through an entry point |
| `ch21-connectors` | 21 | HTTP JSON connector with egress allowlist and sync into ingestion |
| `ch24-knowledge-rag` | 24 | Ingestion pipeline (scan, parse, normalise, classify, chunk) and hybrid retrieval |
| `ch26-platform-api` | 26 | FastAPI control plane: routes, schemas, dependencies, composition root, migrations |
| `ch29-infrastructure` | 29 | Azure Bicep template, AWS Terraform reference scaffold |
| `ch30-agent-studio-ui` | 30 | React 18 + TypeScript + Vite control-plane UI |
| `ch32-identity` | 32 | JWT, password hashing, RBAC roles and clearance, rate limiting |
| `ch33-policy` | 33 | OPA decision client (fails closed) and the Rego policy |
| `ch37-agent-memory` | 37 | Scoped, redacted, relevance-ranked agent memory |
| `ch38-embeddings-vector` | 38 | Embedding providers and vector helpers |
| `ch42-evaluation` | 42 | Golden-set evaluation harness, scoring, quality gate, datasets |
| `ch43-observability` | 43 | Metrics summary and run trace from the event store |
| `ch53-governance` | 53 | Append-only audit log with CSV export |
| `ch57-reference-apps` | 57 | Reference application catalogue |

## Running the checks

```bash
tools/check_all.sh            # installs every repo, imports every module, runs unit tests
                              # with the 85% coverage gate, frontend tests and build,
                              # Terraform validate and Bicep build when those tools exist
```

Requirements: Python 3.12, Node 22, and optionally Terraform and Bicep.

## docs/ folder in each chapter repo

Every chapter folder (`ch11-...` to `ch57-...`) has a `docs/` folder with four diagram files, and its README links to them:

| File | Diagram |
|---|---|
| `docs/architecture.md` | Components and how they relate |
| `docs/request-flow.md` | Sequence of one request through the API, agent, tools or store |
| `docs/agentic-flow.md` | The agent's loop and states (or the module's main control flow where the chapter is library code) |
| `docs/mcp-agent-invocations.md` | How the agent calls MCP tools or the tool registry, with its policy and approval checks |

## Run the stack (Docker Compose)

From this folder:

```bash
docker compose up --build
```

| Service | URL | Notes |
|---|---|---|
| Agent Studio (UI) | http://localhost:25173 | Sign in with a demo user (see the monorepo README) |
| API, Swagger UI | http://localhost:28000/docs | Interactive reference |
| API, OpenAPI 3.1 | http://localhost:28000/openapi.json | Exported copy in `docs/api/openapi.json` |
| PostgreSQL 16 + pgvector | localhost:25432 | Local development credentials only |
| Redis 7 | localhost:26379 | Rate-limit counters and cache |
| OPA | http://localhost:28181 | Built from `ch33-policy`; policy is `ch33-policy/policies/platform/authz.rego` |

Host ports are offset so this stack runs next to the monorepo stack (15432, 16379, 18181, 18000, 15173).
Schema migrations from `ch26-platform-api/database/migrations` are applied on the first start of Postgres.

Run the integration suite against the stack:

```bash
cd ch26-platform-api
INTEGRATION=1 API_URL=http://localhost:28000 pytest tests/integration
```

## Screenshots

Captured from this compose stack (`docs/screenshots/`):

| | |
|---|---|
| ![Sign in](docs/screenshots/00-login.png) Sign in | ![Dashboard](docs/screenshots/dashboard.png) Dashboard |
| ![Agent catalogue](docs/screenshots/agent-catalogue.png) Agent catalogue | ![Agent editor](docs/screenshots/agent-editor.png) Agent editor |
| ![Playground](docs/screenshots/playground.png) Playground | ![Runs](docs/screenshots/runs.png) Run timeline |
| ![Approvals](docs/screenshots/approvals.png) Approvals | ![Documents](docs/screenshots/knowledge-documents.png) Knowledge documents |
| ![Glossary](docs/screenshots/knowledge-glossary.png) Term glossary | ![About](docs/screenshots/knowledge-about.png) About this Project |
| ![Tools and frameworks](docs/screenshots/knowledge-tools-frameworks.png) Tools & Frameworks | ![Code explainer](docs/screenshots/knowledge-code-explainer.png) Code Explainer |
| ![Check my understanding](docs/screenshots/learn-check-my-understanding.png) Check My Understanding | ![API reference](docs/screenshots/api-reference.png) API reference in the UI |
| ![Swagger](docs/screenshots/api-swagger.png) Swagger UI | ![MCP tools](docs/screenshots/admin-tools.png) MCP tools |
| ![Policies](docs/screenshots/admin-policies.png) Policies (OPA) | ![Memory](docs/screenshots/admin-memory.png) Agent memory |
| ![Connectors](docs/screenshots/admin-connectors.png) Connectors | ![Tenant](docs/screenshots/admin-tenant.png) Tenant and quotas |
| ![Audit](docs/screenshots/admin-audit.png) Audit | ![Evaluations](docs/screenshots/admin-evaluations.png) Evaluations |
| ![Observability](docs/screenshots/admin-observability.png) Observability | |

## Standards

What is checked, and how:

| Area | Standard | How it is checked |
|---|---|---|
| HTTP API description | OpenAPI 3.1 | `docs/api/openapi.json` validates with `openapi-spec-validator`; all 59 operations have a summary or description |
| Tools | Model Context Protocol (MCP), FastMCP servers | The three servers expose exactly the five tools in `ch13-mcp-tool-registry/mcp_servers/manifest.json` |
| Tracing | OpenTelemetry | `agentic-core` configures the tracer; OTLP export is on when `OTLP_ENDPOINT` is set |
| Streaming | Server-Sent Events, `Last-Event-ID` resume | Run events stream from `/v1/runs/{id}/events/stream` |
| Policy | Open Policy Agent (Rego) | Decisions are fail-closed; the Rego policy has its own tests in `ch33-policy` |
| Containers | OCI images, non-root user, health checks | `ch26-platform-api/Dockerfile` runs as a non-root user with a `HEALTHCHECK` |
| Configuration | Twelve-Factor app (config from environment) | `agentic-core` settings are read from environment variables |

The error envelope (`code`, `message`, `trace_id`, `details`) is this project's own format.
It is not RFC 9457 problem details.

## Source of truth

These repos are now the source of truth for the code. The original monorepo pack is kept as a reference and the compose stack
it was built with. Its code is not updated with the fixes made here, so do not regenerate
these repos from it.

## Open items

- Bundled copies: a copy in another repo must be updated by hand when its owner changes. `tools/gen_readmes.py` lists them, but nothing enforces that they match. A check that compares each copy with its owner is not written yet.
- Frontend dev toolchain: `npm audit` still reports 3 advisories in vitest (2 critical, dev-only, not in the production bundle). The fix needs vitest 5 with vite 8, which currently conflicts with `@vitejs/plugin-react` in the peer tree.
- Branch coverage is measured for some repos but not gated.
- Coverage gaps accepted: `ch13` stdio `__main__` entry points, two defensive guards in `ch20`.
- Azure: `main.bicep` compiles and lints, but it has not been deployed. Terraform validates but has no live apply.
- The CI workflow in `.github/workflows/ci.yml` assumes the chapter repos sit side by side in one checkout. Publishing them as separate remotes needs a workspace repo or a checkout step per repo.

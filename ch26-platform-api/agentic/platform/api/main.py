"""FastAPI application: Enterprise Agentic AI Platform API.

Swagger UI: /docs   OpenAPI 3.1: /openapi.json   Health: /health/live, /health/ready
Run locally:  uvicorn backend.api_gateway.main:app --reload
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from agentic.platform.api.deps import set_container
from agentic.platform.api.routes import agents, connectors, evaluations, governance, knowledge, memory, platform, tools
from agentic.core.config import get_settings
from agentic.platform.container import build_container
from agentic.core.errors import install_error_handlers
from agentic.core.observability.context import new_trace_id, set_trace_id
from agentic.core.observability.logging import configure_logging, get_logger
from agentic.core.observability.tracing import configure_tracing

log = get_logger(__name__)

DESCRIPTION = """
Enterprise agentic AI platform control plane and execution API.

**Authentication.** `POST /v1/auth/login` returns a bearer token. Send `Authorization: Bearer <token>` on every other call.
Tenant context comes only from verified token claims.

**Authorization.** Role-based permissions gate each route. OPA decides per tool call and per document classification.

**Errors.** Every error is `{code, message, trace_id, details}`. Quote `trace_id` when you report a problem.

**Idempotency.** `POST /v1/agents/{id}/runs` requires `Idempotency-Key`. Replays return the original run.

**Pagination.** List endpoints return `{items, next_cursor}`. Pass `cursor` back unchanged.

**Streaming.** `GET /v1/runs/{id}/events/stream` is Server-Sent Events. Resume with `Last-Event-ID`.

**Trace correlation.** Each response carries `X-Trace-Id`.
"""

TAGS = [
    {"name": "Health", "description": "Liveness, readiness and build information."},
    {"name": "Identity", "description": "Login and the current principal."},
    {"name": "Agents", "description": "Agent catalogue and lifecycle: draft, pending approval, active, disabled."},
    {"name": "Runs", "description": "Run lifecycle, events, streaming and cancellation."},
    {"name": "Approvals", "description": "Human-in-the-loop decisions for side-effecting actions."},
    {"name": "Knowledge base", "description": "Collections, the ingestion pipeline, hybrid search and embeddings."},
    {"name": "Tools and MCP registry", "description": "Registered MCP tools, enablement and invocation."},
    {"name": "Policy", "description": "Policy bundle, simulation and recorded decisions (OPA)."},
    {"name": "Agent memory", "description": "Governed short-term, episodic, semantic and procedural memory."},
    {"name": "Connectors", "description": "Enterprise connectors with egress control and incremental sync."},
    {"name": "Evaluation", "description": "Golden suites and release gates."},
    {"name": "Observability", "description": "KPIs, cost and run traces."},
    {"name": "Governance and audit", "description": "Audit log and export."},
    {"name": "Tenants and quotas", "description": "Tenant settings, quotas and usage."},
    {"name": "Reference applications", "description": "PRD-018 reference apps with threat models and runbooks."},
]


def _set_default_header(response, name: str, value: str) -> None:
    if name not in response.headers:
        response.headers[name] = value


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):  # type: ignore[no-untyped-def]
        settings = get_settings()
        configure_logging()
        configure_tracing(settings)
        container = build_container(settings)
        container.db.open()
        if settings.demo_seed:
            from agentic.platform.bootstrap import seed_demo

            seed_demo(container)
        set_container(container)
        log.info("platform started (llm=%s, embeddings=%s)", settings.llm_provider, settings.embedding_provider)
        yield
        set_container(None)
        container.shutdown()

    app = FastAPI(
        title="Enterprise Agentic AI Platform API",
        version=get_settings().app_version,
        description=DESCRIPTION,
        openapi_tags=TAGS,
        docs_url="/docs",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )
    origins = [o.strip() for o in get_settings().cors_origins.split(",") if o.strip()]
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])

    @app.middleware("http")
    async def trace_and_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        trace = new_trace_id(request.headers.get("traceparent"))
        set_trace_id(trace)
        response = await call_next(request)
        # Defaults only: a route that already sets a header (e.g. the SSE stream's Cache-Control) keeps it.
        _set_default_header(response, "X-Trace-Id", trace)
        _set_default_header(response, "X-Content-Type-Options", "nosniff")
        _set_default_header(response, "X-Frame-Options", "DENY")
        _set_default_header(response, "Referrer-Policy", "no-referrer")
        if request.url.path.startswith("/v1/"):
            _set_default_header(response, "Cache-Control", "no-store")
        return response

    install_error_handlers(app)
    for router in (platform.health_router, platform.meta_router, platform.auth_router, platform.reference_router,
                   agents.router, agents.runs_router, agents.approvals_router, knowledge.router, tools.router,
                   tools.policy_router, memory.router, connectors.router, evaluations.router,
                   governance.tenant_router, governance.governance_router, governance.observability_router):
        app.include_router(router)
    return app


app = create_app()

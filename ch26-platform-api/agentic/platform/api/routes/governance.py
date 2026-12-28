"""Tenant administration and quotas, usage, audit and governance export, and observability views."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from agentic.platform.api.deps import current_principal, get_container, require
from agentic.platform.api.schemas import AuditPage, ErrorEnvelope, ObservabilitySummary, Quotas, RunTrace, TenantOut, TenantUsage
from agentic.observability import metrics
from agentic.core.observability.context import current_trace_id
from agentic.identity.auth import Principal

tenant_router = APIRouter(prefix="/v1/tenants", tags=["Tenants and quotas"])
governance_router = APIRouter(prefix="/v1/governance", tags=["Governance and audit"])
observability_router = APIRouter(prefix="/v1/observability", tags=["Observability"])

_DEFAULT_QUOTAS = {"max_concurrent_runs": 4, "max_tokens_per_run": 20000, "requests_per_minute": 120,
                   "max_storage_mb": 512, "max_connectors": 5}


def _tenant_view(tenant_id: str) -> dict:
    c = get_container()
    tenant = c.db.fetch_one("SELECT id, slug, name, status FROM tenants WHERE id = %s", (tenant_id,))
    settings = c.db.fetch_one("SELECT * FROM tenant_settings WHERE tenant_id = %s", (tenant_id,)) or {}
    quotas = {k: settings.get(k, v) for k, v in _DEFAULT_QUOTAS.items()}
    return {**tenant, "memory_enabled": bool(settings.get("memory_enabled", True)), "quotas": quotas}


@tenant_router.get("/current", response_model=TenantOut, summary="Current tenant, quotas and memory switch")
def current_tenant(principal: Principal = Depends(current_principal)) -> dict:
    return _tenant_view(principal.tenant_id)


@tenant_router.put("/current/quotas", response_model=TenantOut, summary="Update tenant quotas",
                   description="Concurrency, token budget, request rate, storage and connector limits. Audited.",
                   responses={403: {"model": ErrorEnvelope}})
def update_quotas(body: Quotas, principal: Principal = Depends(require("tenants:manage"))) -> dict:
    c = get_container()
    c.db.execute(
        """INSERT INTO tenant_settings (tenant_id, max_concurrent_runs, max_tokens_per_run, requests_per_minute,
                                        max_storage_mb, max_connectors)
           VALUES (%s, %s, %s, %s, %s, %s)
           ON CONFLICT (tenant_id) DO UPDATE SET max_concurrent_runs = EXCLUDED.max_concurrent_runs,
             max_tokens_per_run = EXCLUDED.max_tokens_per_run, requests_per_minute = EXCLUDED.requests_per_minute,
             max_storage_mb = EXCLUDED.max_storage_mb, max_connectors = EXCLUDED.max_connectors, updated_at = now()""",
        (principal.tenant_id, body.max_concurrent_runs, body.max_tokens_per_run, body.requests_per_minute,
         body.max_storage_mb, body.max_connectors),
    )
    c.audit.record(tenant_id=principal.tenant_id, actor_id=principal.user_id, action="tenant.quotas_updated",
                   resource_type="tenant", resource_id=principal.tenant_id, trace_id=current_trace_id(),
                   event=body.model_dump())
    return _tenant_view(principal.tenant_id)


@tenant_router.get("/current/usage", response_model=TenantUsage, summary="Current consumption against quotas")
def usage(principal: Principal = Depends(require("observability:read"))) -> dict:
    c = get_container()
    t = principal.tenant_id
    concurrent = c.db.fetch_one("SELECT count(*) AS n FROM agent_runs WHERE tenant_id = %s AND status IN "
                                "('queued','running','waiting_approval')", (t,))
    today = c.db.fetch_one("SELECT count(*) AS n, coalesce(sum((usage->>'prompt_tokens')::int + "
                           "(usage->>'completion_tokens')::int), 0) AS tokens FROM agent_runs "
                           "WHERE tenant_id = %s AND created_at >= date_trunc('day', now())", (t,))
    docs = c.db.fetch_one("SELECT count(*) AS n, coalesce(sum(size_bytes), 0) AS bytes FROM knowledge_documents "
                          "WHERE tenant_id = %s AND status <> 'deleted'", (t,))
    return {"concurrent_runs": int(concurrent["n"]), "runs_today": int(today["n"]),
            "tokens_today": int(today["tokens"]), "documents": int(docs["n"]), "storage_bytes": int(docs["bytes"])}


@governance_router.get("/audit", response_model=AuditPage, summary="Audit events (paged, newest first)",
                       description="Authentication, policy, tool, approval, memory, connector, quota and administrative actions.")
def audit(limit: int = Query(50, ge=1, le=200), cursor: str | None = None,
          principal: Principal = Depends(require("governance:read"))) -> dict:
    return get_container().audit.list(principal.tenant_id, limit=limit, cursor=cursor)


@governance_router.get("/audit/export", summary="Export audit events as CSV", response_class=Response,
                       responses={200: {"content": {"text/csv": {}}, "description": "CSV export"}})
def audit_export(principal: Principal = Depends(require("governance:read"))) -> Response:
    body = get_container().audit.export_csv(principal.tenant_id)
    return Response(content=body, media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="audit-export.csv"'})


@observability_router.get("/summary", response_model=ObservabilitySummary, summary="Operational KPIs",
                          description="Run counts, success rate, p50/p95 latency, tokens, estimated cost by agent and model, and an hourly series.")
def summary(window: str = Query("24h", pattern="^(1h|24h|7d)$"),
            principal: Principal = Depends(require("observability:read"))) -> dict:
    return metrics.summary(get_container().db, principal.tenant_id, window)


@observability_router.get("/runs/{run_id}/trace", response_model=RunTrace, summary="Run trace as spans",
                          description="A waterfall of the run: agent steps, memory, knowledge, model calls, policy decisions, tools and approvals.")
def run_trace(run_id: UUID, principal: Principal = Depends(require("observability:read"))) -> dict:
    return metrics.trace(get_container().db, principal.tenant_id, str(run_id))

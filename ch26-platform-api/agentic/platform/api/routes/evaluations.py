"""Evaluation suites and release gates (PRD-012)."""

from __future__ import annotations

import json
from fastapi import APIRouter, Depends, Query

from agentic.platform.api.deps import get_container, require
from agentic.core.pagination import decode_cursor, encode_cursor
from agentic.platform.api.schemas import ErrorEnvelope, EvalReportOut, EvalReportPage, EvalRunRequest, EvalSuiteOut
from agentic.core.errors import AppError
from agentic.evaluation.harness import run_suite
from agentic.core.observability.context import current_trace_id
from agentic.identity.auth import Principal
from agentic.identity.rbac import allowed_classifications

router = APIRouter(prefix="/v1/evaluations", tags=["Evaluation"])


@router.get("/suites", response_model=list[EvalSuiteOut], summary="Evaluation suites and their release gates")
def list_suites(principal: Principal = Depends(require("evaluations:run"))) -> list[dict]:
    return [
        {"name": s.name, "description": s.description, "template": s.template, "cases": len(s.cases),
         "dataset_version": s.version, "gate": dict(s.gate)}
        for s in get_container().suites.values()
    ]


@router.post(
    "/runs",
    response_model=EvalReportOut,
    summary="Run a suite against an agent and evaluate the release gate",
    description=(
        "Runs every golden case through the agent's template with the caller's identity, so tenant, clearance, "
        "policy and audit all apply. The report records agent version, model and dataset version for traceability."
    ),
    responses={404: {"model": ErrorEnvelope}, 422: {"model": ErrorEnvelope, "description": "Suite does not match the agent template"}},
)
def run(body: EvalRunRequest, principal: Principal = Depends(require("evaluations:run"))) -> dict:
    c = get_container()
    suite = c.suites.get(body.suite)
    if suite is None:
        raise AppError(404, "NOT_FOUND", "Suite not found")
    agent = c.db.fetch_one("SELECT id, name, version, template, configuration FROM agents WHERE tenant_id = %s AND id = %s",
                           (principal.tenant_id, str(body.agent_id)))
    if agent is None:
        raise AppError(404, "NOT_FOUND", "Agent not found")
    if agent["template"] != suite.template:
        raise AppError(422, "SUITE_TEMPLATE_MISMATCH", f"Suite targets the {suite.template} template",
                       {"agent_template": agent["template"]})
    collection_ids = [str(x) for x in (agent["configuration"] or {}).get("knowledge_collection_ids", [])]
    if not collection_ids:
        first = c.db.fetch_one("SELECT id FROM knowledge_collections WHERE tenant_id = %s ORDER BY created_at LIMIT 1",
                               (principal.tenant_id,))
        collection_ids = [str(first["id"])] if first else []
    report = run_suite(
        suite, deps=c.deps, tenant_id=principal.tenant_id, actor_id=principal.user_id, roles=principal.roles,
        permissions=principal.permissions, allowed_classifications=tuple(allowed_classifications(principal.roles)),
        collection_ids=collection_ids, agent_id=str(agent["id"]), agent_version=agent["version"],
        model_name=c.llm.model_name, spec_name=agent["name"],
    )
    row = c.db.fetch_one(
        """INSERT INTO evaluation_runs (tenant_id, suite, agent_id, agent_version, model, dataset_version,
                                        metrics, gate_passed, cases, started_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s::jsonb, %s) RETURNING id""",
        (principal.tenant_id, suite.name, str(agent["id"]), agent["version"], report["model"], report["dataset_version"],
         json.dumps(report["metrics"]), report["gate_passed"], json.dumps(report["cases"]), report["started_at"]),
    )
    c.audit.record(tenant_id=principal.tenant_id, actor_id=principal.user_id, action="evaluation.completed",
                   resource_type="agent", resource_id=str(agent["id"]), trace_id=current_trace_id(),
                   event={"suite": suite.name, "gate_passed": report["gate_passed"]})
    return dict(report, id=row["id"])


@router.get("/runs", response_model=EvalReportPage, summary="Stored evaluation reports (paged)")
def list_reports(limit: int = Query(20, ge=1, le=100), cursor: str | None = None,
                 principal: Principal = Depends(require("evaluations:run"))) -> dict:
    c = get_container()
    params: list = [principal.tenant_id]
    where = "tenant_id = %s"
    if cursor:
        completed, row_id = decode_cursor(cursor)
        where += " AND (completed_at, id) < (%s, %s)"
        params += [completed, row_id]
    rows = c.db.fetch_all(
        f"""SELECT id, suite, agent_id, agent_version, model, dataset_version, metrics, gate_passed, cases,
                   started_at, completed_at FROM evaluation_runs WHERE {where}
            ORDER BY completed_at DESC, id DESC LIMIT %s""",
        params + [limit + 1],
    )
    items = [{**r, "gate_passed": r["gate_passed"]} for r in rows[:limit]]
    nxt = encode_cursor(items[-1]["completed_at"], items[-1]["id"]) if len(rows) > limit and items else None
    return {"items": items, "next_cursor": nxt}


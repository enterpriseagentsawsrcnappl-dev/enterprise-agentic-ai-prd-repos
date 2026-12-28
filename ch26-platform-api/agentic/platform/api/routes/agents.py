"""Agent catalogue, lifecycle (draft -> pending_approval -> active), runs, and human approvals."""

from __future__ import annotations

import json
import time
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import StreamingResponse

from agentic.agent_sdk.events import TERMINAL, TERMINAL_STATUSES
from agentic.agent_sdk.contracts import RunContext
from agentic.agents.registry import default_configuration, supports
from agentic.platform.api.deps import current_principal, enforce_rate_limit, get_container, idempotency_key, require
from agentic.core.pagination import decode_cursor, encode_cursor
from agentic.platform.api.schemas import (
    AgentCreate,
    AgentOut,
    AgentPage,
    AgentUpdate,
    ApprovalAction,
    ApprovalDecision,
    ApprovalOut,
    ApprovalPage,
    ErrorEnvelope,
    RunCreate,
    RunEventPage,
    RunOut,
    RunPage,
    ToolOut,
)
from agentic.core.errors import AppError
from agentic.core.observability.context import current_trace_id
from agentic.identity.auth import Principal
from agentic.identity.rbac import allowed_classifications

router = APIRouter(prefix="/v1", tags=["Agents"])
runs_router = APIRouter(prefix="/v1", tags=["Runs"])
approvals_router = APIRouter(prefix="/v1/approvals", tags=["Approvals"])

_AGENT_COLS = "id, name, description, framework, template, status, version, configuration, created_at, updated_at"
_TERMINAL_STATUS = {"succeeded", "failed", "cancelled"}


def _merge_config(base: dict, patch: dict | None) -> dict:
    merged = dict(base)
    for key, value in (patch or {}).items():
        if value is not None:
            merged[key] = [str(v) for v in value] if key == "knowledge_collection_ids" else value
    return merged


def _agent_or_404(tenant_id: str, agent_id: UUID | str) -> dict:
    c = get_container()
    row = c.db.fetch_one(f"SELECT {_AGENT_COLS} FROM agents WHERE tenant_id = %s AND id = %s", (tenant_id, str(agent_id)))
    if row is None:
        raise AppError(404, "NOT_FOUND", "Agent not found")
    return row


# ---- agents ----------------------------------------------------------------
@router.get("/agents", response_model=AgentPage, summary="List agents in the caller's tenant",
            dependencies=[Depends(enforce_rate_limit)])
def list_agents(limit: int = Query(20, ge=1, le=100), cursor: str | None = None,
                principal: Principal = Depends(require("agents:read"))) -> dict:
    c = get_container()
    params: list = [principal.tenant_id]
    where = "tenant_id = %s"
    if cursor:
        created_at, row_id = decode_cursor(cursor)
        where += " AND (created_at, id) < (%s, %s)"
        params += [created_at, row_id]
    rows = c.db.fetch_all(f"SELECT {_AGENT_COLS} FROM agents WHERE {where} ORDER BY created_at DESC, id DESC LIMIT %s",
                          params + [limit + 1])
    items = rows[:limit]
    nxt = encode_cursor(items[-1]["created_at"], items[-1]["id"]) if len(rows) > limit and items else None
    return {"items": items, "next_cursor": nxt}


@router.post("/agents", response_model=AgentOut, status_code=201, summary="Create a draft agent from a template",
             description="Creates version 1 in draft. Framework and template must be a supported pair (ADR-002 parity matrix).",
             responses={409: {"model": ErrorEnvelope}, 422: {"model": ErrorEnvelope}},
             dependencies=[Depends(enforce_rate_limit)])
def create_agent(body: AgentCreate, principal: Principal = Depends(require("agents:write"))) -> dict:
    c = get_container()
    if not supports(body.framework, body.template):
        raise AppError(422, "FRAMEWORK_TEMPLATE_UNSUPPORTED",
                       f"{body.framework} does not support the {body.template} template in this release")
    config = _merge_config(default_configuration(body.template),
                           body.configuration.model_dump(exclude_none=True) if body.configuration else None)
    row = c.db.fetch_one(
        f"""INSERT INTO agents (tenant_id, name, description, framework, template, configuration, status, version)
            VALUES (%s, %s, %s, %s, %s, %s::jsonb, 'draft', 1)
            ON CONFLICT (tenant_id, name, version) DO NOTHING RETURNING {_AGENT_COLS}""",
        (principal.tenant_id, body.name, body.description, body.framework, body.template, json.dumps(config)),
    )
    if row is None:
        raise AppError(409, "CONFLICT", f"An agent named '{body.name}' already exists")
    c.audit.record(tenant_id=principal.tenant_id, actor_id=principal.user_id, action="agent.created",
                   resource_type="agent", resource_id=str(row["id"]), trace_id=current_trace_id(),
                   event={"template": body.template, "framework": body.framework})
    return row


@router.get("/agents/{agent_id}", response_model=AgentOut, summary="Get an agent")
def get_agent(agent_id: UUID, principal: Principal = Depends(require("agents:read"))) -> dict:
    return _agent_or_404(principal.tenant_id, agent_id)


@router.patch("/agents/{agent_id}", response_model=AgentOut, summary="Update an agent configuration",
              description="Bumps the version and returns the agent to draft; an active agent must be re-approved.",
              responses={404: {"model": ErrorEnvelope}})
def update_agent(agent_id: UUID, body: AgentUpdate, principal: Principal = Depends(require("agents:write"))) -> dict:
    c = get_container()
    current = _agent_or_404(principal.tenant_id, agent_id)
    config = _merge_config(current["configuration"], body.configuration.model_dump(exclude_none=True) if body.configuration else None)
    row = c.db.fetch_one(
        f"""UPDATE agents SET description = COALESCE(%s, description), configuration = %s::jsonb,
            version = version + 1, status = 'draft', updated_at = now()
            WHERE id = %s AND tenant_id = %s RETURNING {_AGENT_COLS}""",
        (body.description, json.dumps(config), str(agent_id), principal.tenant_id),
    )
    c.audit.record(tenant_id=principal.tenant_id, actor_id=principal.user_id, action="agent.updated",
                   resource_type="agent", resource_id=str(agent_id), trace_id=current_trace_id(),
                   event={"version": row["version"]})
    return row


@router.post("/agents/{agent_id}/submit", response_model=AgentOut, summary="Submit a draft for approval")
def submit_agent(agent_id: UUID, principal: Principal = Depends(require("agents:submit"))) -> dict:
    c = get_container()
    current = _agent_or_404(principal.tenant_id, agent_id)
    if current["status"] != "draft":
        raise AppError(409, "CONFLICT", f"Only draft agents can be submitted (status is {current['status']})")
    row = c.db.fetch_one(f"UPDATE agents SET status = 'pending_approval', updated_at = now() WHERE id = %s RETURNING {_AGENT_COLS}",
                         (str(agent_id),))
    c.audit.record(tenant_id=principal.tenant_id, actor_id=principal.user_id, action="agent.submitted",
                   resource_type="agent", resource_id=str(agent_id), trace_id=current_trace_id(), event={})
    return row


@router.post("/agents/{agent_id}/approve", response_model=AgentOut, summary="Publish or reject a submitted agent",
             description="Security administrators only. Publishing makes the agent runnable; rejecting returns it to draft.",
             responses={409: {"model": ErrorEnvelope}})
def approve_agent(agent_id: UUID, body: ApprovalAction, principal: Principal = Depends(require("agents:approve"))) -> dict:
    c = get_container()
    current = _agent_or_404(principal.tenant_id, agent_id)
    if current["status"] != "pending_approval":
        raise AppError(409, "CONFLICT", "Only agents pending approval can be published or rejected")
    if body.decision == "publish":
        row = c.db.fetch_one(
            f"""UPDATE agents SET status = 'active', approved_by = %s, approved_at = now(), updated_at = now()
                WHERE id = %s RETURNING {_AGENT_COLS}""", (principal.user_id, str(agent_id)))
    else:
        row = c.db.fetch_one(f"UPDATE agents SET status = 'draft', updated_at = now() WHERE id = %s RETURNING {_AGENT_COLS}",
                             (str(agent_id),))
    c.audit.record(tenant_id=principal.tenant_id, actor_id=principal.user_id, action=f"agent.{body.decision}",
                   resource_type="agent", resource_id=str(agent_id), trace_id=current_trace_id(),
                   event={"reason": body.reason})
    return row


@router.get("/agents/{agent_id}/tools", response_model=list[ToolOut],
            summary="Tools this agent may discover",
            description="Only tools that are in the agent's configuration, enabled for the tenant, and allowed by policy for the caller.")
def agent_tools(agent_id: UUID, principal: Principal = Depends(require("agents:read"))) -> list[dict]:
    c = get_container()
    agent = _agent_or_404(principal.tenant_id, agent_id)
    ctx = _ctx_for(principal, agent_id=str(agent["id"]))
    names = tuple(agent["configuration"].get("tools", []))
    visible = c.gateway.discover(ctx, names)
    by_name = {t["name"]: t for t in c.registry.effective(principal.tenant_id)}
    return [by_name[v["name"]] for v in visible]


def _ctx_for(principal: Principal, **extra) -> RunContext:  # type: ignore[no-untyped-def]
    return RunContext(
        tenant_id=principal.tenant_id, actor_id=principal.user_id, roles=principal.roles,
        permissions=principal.permissions, allowed_classifications=tuple(allowed_classifications(principal.roles)),
        trace_id=current_trace_id(), **extra,
    )


# ---- runs ------------------------------------------------------------------
_RUN_SELECT = """
    SELECT r.id, r.agent_id, a.name AS agent_name, r.status, r.input, r.output, r.error_code, r.trace_id,
           r.created_at, r.started_at, r.completed_at, r.usage, r.created_by
    FROM agent_runs r JOIN agents a ON a.id = r.agent_id
"""


def _run_out(row: dict) -> dict:
    return {k: v for k, v in row.items() if k != "created_by"}


@runs_router.post(
    "/agents/{agent_id}/runs",
    response_model=RunOut,
    status_code=202,
    summary="Start a run (idempotent)",
    description=(
        "Requires the Idempotency-Key header. Replaying the same key returns the original run with 200 instead of "
        "starting a second one. The run executes asynchronously; follow it at /v1/runs/{id}/events/stream."
    ),
    responses={
        200: {"description": "Idempotent replay of an existing run", "model": RunOut},
        400: {"model": ErrorEnvelope, "description": "Missing Idempotency-Key"},
        409: {"model": ErrorEnvelope, "description": "Key reused for a different agent"},
        429: {"model": ErrorEnvelope, "description": "Concurrent run quota reached"},
    },
    dependencies=[Depends(enforce_rate_limit)],
)
def create_run(agent_id: UUID, body: RunCreate, response: Response, key: str = Depends(idempotency_key),
               principal: Principal = Depends(require("runs:create"))) -> dict:
    c = get_container()
    agent = _agent_or_404(principal.tenant_id, agent_id)
    if agent["status"] != "active":
        raise AppError(409, "AGENT_NOT_PUBLISHED", "Only published (active) agents can run")
    collection_ids = [str(x) for x in body.input.collection_ids]
    for cid in collection_ids:
        c.knowledge.get_collection(principal.tenant_id, cid)
    tenant_row = c.db.fetch_one("SELECT max_concurrent_runs FROM tenant_settings WHERE tenant_id = %s", (principal.tenant_id,))
    max_concurrent = int(tenant_row["max_concurrent_runs"]) if tenant_row else 4
    active = c.db.fetch_one(
        "SELECT count(*) AS n FROM agent_runs WHERE tenant_id = %s AND status IN ('queued','running','waiting_approval')",
        (principal.tenant_id,))
    existing = c.db.fetch_one(_RUN_SELECT + " WHERE r.tenant_id = %s AND r.idempotency_key = %s",
                              (principal.tenant_id, key))
    if existing is not None:
        if str(existing["agent_id"]) != str(agent_id):
            raise AppError(409, "IDEMPOTENCY_KEY_REUSED", "This Idempotency-Key was used for a different agent")
        response.status_code = 200
        return _run_out(existing)
    if active and int(active["n"]) >= max_concurrent:
        raise AppError(429, "QUOTA_EXCEEDED", "Concurrent run quota reached for this tenant",
                       {"max_concurrent_runs": max_concurrent})
    payload = body.input.model_dump(mode="json", exclude_none=True)
    payload["collection_ids"] = collection_ids
    principal_id = body.input.principal_id or principal.user_id
    row = c.db.fetch_one(
        f"""INSERT INTO agent_runs (tenant_id, agent_id, agent_version, idempotency_key, status, input, trace_id,
                                    principal_id, created_by)
            VALUES (%s, %s, %s, %s, 'queued', %s::jsonb, %s, %s, %s)
            RETURNING id, agent_id, status, input, output, error_code, trace_id, created_at, started_at, completed_at, usage""",
        (principal.tenant_id, str(agent_id), agent["version"], key, json.dumps(payload), current_trace_id(),
         principal_id, principal.user_id),
    )
    c.events.emit(tenant_id=principal.tenant_id, run_id=str(row["id"]), trace_id=current_trace_id(),
                  event_type="run.queued", data={"agent": agent["name"], "principal_id": principal_id})
    c.audit.record(tenant_id=principal.tenant_id, actor_id=principal.user_id, action="run.created",
                   resource_type="agent_run", resource_id=str(row["id"]), trace_id=current_trace_id(),
                   event={"agent_id": str(agent_id), "agent_version": agent["version"]})
    c.runtime.submit(str(row["id"]))
    return dict(row, agent_name=agent["name"])


def _run_or_404(principal: Principal, run_id: UUID | str) -> dict:
    c = get_container()
    row = c.db.fetch_one(_RUN_SELECT + " WHERE r.tenant_id = %s AND r.id = %s", (principal.tenant_id, str(run_id)))
    if row is None:
        raise AppError(404, "NOT_FOUND", "Run not found")
    # Attribute check: operators may see every run; other users only their own.
    if not principal.has("observability:read") and row["created_by"] != principal.user_id:
        raise AppError(404, "NOT_FOUND", "Run not found")
    return row


@runs_router.get("/runs", response_model=RunPage, summary="List runs",
                 description="Operators (observability:read) see all tenant runs; other users see their own.")
def list_runs(limit: int = Query(20, ge=1, le=100), cursor: str | None = None,
              status: Literal["queued", "running", "waiting_approval", "succeeded", "failed", "cancelled"] | None = None,
              principal: Principal = Depends(require("runs:read"))) -> dict:
    c = get_container()
    params: list = [principal.tenant_id]
    where = "r.tenant_id = %s"
    if not principal.has("observability:read"):
        where += " AND r.created_by = %s"
        params.append(principal.user_id)
    if status:
        where += " AND r.status = %s"
        params.append(status)
    if cursor:
        created_at, row_id = decode_cursor(cursor)
        where += " AND (r.created_at, r.id) < (%s, %s)"
        params += [created_at, row_id]
    rows = c.db.fetch_all(
        _RUN_SELECT + f" WHERE {where} ORDER BY r.created_at DESC, r.id DESC LIMIT %s",
        params + [limit + 1],
    )
    items = [_run_out(r) for r in rows[:limit]]
    nxt = encode_cursor(rows[limit - 1]["created_at"], rows[limit - 1]["id"]) if len(rows) > limit else None
    return {"items": items, "next_cursor": nxt}


@runs_router.get("/runs/{run_id}", response_model=RunOut, summary="Get a run")
def get_run(run_id: UUID, principal: Principal = Depends(require("runs:read"))) -> dict:
    row = _run_or_404(principal, run_id)
    return _run_out(row)


@runs_router.get("/runs/{run_id}/events", response_model=RunEventPage, summary="List run events (paged)",
                 description="Cursor is the last seq returned. Events follow the envelope in api-conventions.md.")
def list_events(run_id: UUID, after: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=500),
                principal: Principal = Depends(require("runs:read"))) -> dict:
    c = get_container()
    _run_or_404(principal, run_id)
    items = c.events.list(tenant_id=principal.tenant_id, run_id=str(run_id), after=after, limit=limit)
    return {"items": items, "next_cursor": str(items[-1]["seq"]) if len(items) == limit else None}


@runs_router.get(
    "/runs/{run_id}/events/stream",
    summary="Stream run events (Server-Sent Events)",
    description=(
        "text/event-stream. Each frame has `id:` (the seq cursor), `event:` (event_type) and `data:` (JSON envelope). "
        "Reconnect with the Last-Event-ID header or ?after=. The stream ends after a terminal event. "
        "Heartbeat comments are sent while idle."
    ),
    responses={200: {"content": {"text/event-stream": {}}, "description": "SSE stream"}},
)
def stream_events(run_id: UUID, request: Request, after: int | None = Query(None, ge=0),
                  principal: Principal = Depends(require("runs:read"))) -> StreamingResponse:
    c = get_container()
    _run_or_404(principal, run_id)
    header = request.headers.get("last-event-id")
    cursor = after if after is not None else (int(header) if header and header.isdigit() else 0)
    interval = c.settings.run_event_poll_interval_s

    def generate():  # type: ignore[no-untyped-def]
        last_heartbeat = time.monotonic()
        position = cursor
        while True:
            events = c.events.list(tenant_id=principal.tenant_id, run_id=str(run_id), after=position, limit=200)
            for ev in events:
                position = ev["seq"]
                yield f"id: {ev['seq']}\nevent: {ev['event_type']}\ndata: {json.dumps(ev, default=str)}\n\n"
                if ev["event_type"] in TERMINAL:
                    return
            row = c.db.fetch_one("SELECT status FROM agent_runs WHERE id = %s", (str(run_id),))
            if row and row["status"] in TERMINAL_STATUSES and not events:
                return
            if time.monotonic() - last_heartbeat > 15:
                yield ": heartbeat\n\n"
                last_heartbeat = time.monotonic()
            time.sleep(interval)

    return StreamingResponse(generate(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@runs_router.post("/runs/{run_id}/cancel", response_model=RunOut, summary="Request cancellation",
                  description="Stops a running run at its next checkpoint. A run waiting for approval is cancelled immediately and its pending approvals are rejected.",
                  responses={409: {"model": ErrorEnvelope}})
def cancel_run(run_id: UUID, principal: Principal = Depends(require("runs:cancel"))) -> dict:
    c = get_container()
    row = _run_or_404(principal, run_id)
    if row["status"] in _TERMINAL_STATUS:
        raise AppError(409, "CONFLICT", f"Run is already {row['status']}")
    c.db.execute("UPDATE agent_runs SET cancel_requested = true, updated_at = now() WHERE id = %s", (str(run_id),))
    if row["status"] == "waiting_approval":
        c.db.execute("UPDATE approvals SET status = 'rejected', decided_by = %s, decided_at = now(), reason = 'run cancelled' "
                     "WHERE run_id = %s AND status = 'pending'", (principal.user_id, str(run_id)))
        c.db.execute("UPDATE agent_runs SET status = 'cancelled', completed_at = now(), error_code = 'RUN_CANCELLED', "
                     "updated_at = now() WHERE id = %s", (str(run_id),))
        c.events.emit(tenant_id=principal.tenant_id, run_id=str(run_id), trace_id=row["trace_id"] or "",
                      event_type="run.cancelled", data={"status": "cancelled", "error_code": "RUN_CANCELLED"})
    return _run_out(_run_or_404(principal, run_id))


# ---- approvals -------------------------------------------------------------
@approvals_router.get("", response_model=ApprovalPage, summary="List approval tasks",
                      description="Filter by status. Pending tasks expire after the configured TTL.")
def list_approvals(status: Literal["pending", "approved", "rejected", "expired"] | None = "pending",
                   limit: int = Query(20, ge=1, le=100), cursor: str | None = None,
                   principal: Principal = Depends(require("approvals:decide"))) -> dict:
    return get_container().approvals.list(principal.tenant_id, status, limit, cursor)


@approvals_router.post("/{approval_id}/decision", response_model=ApprovalOut,
                       summary="Approve or reject a side-effecting action",
                       description=(
                           "Separation of duties: the requester cannot decide their own approval. A decision resumes the "
                           "paused run from its checkpoint."
                       ),
                       responses={403: {"model": ErrorEnvelope}, 409: {"model": ErrorEnvelope}})
def decide(approval_id: UUID, body: ApprovalDecision, principal: Principal = Depends(require("approvals:decide"))) -> dict:
    c = get_container()
    current = c.approvals.get(principal.tenant_id, str(approval_id))
    if current["requested_by"] == principal.user_id:
        raise AppError(403, "SEPARATION_OF_DUTIES", "The requester cannot approve their own action")
    row = c.approvals.decide(tenant_id=principal.tenant_id, approval_id=str(approval_id),
                             decided_by=principal.user_id, decision=body.decision, reason=body.reason)
    run = c.db.fetch_one("SELECT trace_id, status FROM agent_runs WHERE id = %s", (str(row["run_id"]),))
    c.audit.record(tenant_id=principal.tenant_id, actor_id=principal.user_id, action=f"approval.{row['status']}",
                   resource_type="approval", resource_id=str(approval_id), trace_id=current_trace_id(),
                   event={"tool": row["tool_name"], "risk": row["risk"], "run_id": str(row["run_id"])})
    if run and run["status"] == "waiting_approval":
        # The gate emits approval.decided when the run resumes, so the decision is recorded once in the timeline.
        c.runtime.resume(str(row["run_id"]), {"approval_id": str(approval_id), "status": row["status"]})
    return row

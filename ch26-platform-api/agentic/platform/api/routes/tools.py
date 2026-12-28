"""MCP tool registry, direct tool invocation, and policy simulation and decisions (PRD-005, PRD-010)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from agentic.agent_sdk.contracts import RunContext
from agentic.platform.api.deps import enforce_rate_limit, get_container, require
from agentic.core.pagination import decode_cursor, encode_cursor
from agentic.platform.api.schemas import (
    ErrorEnvelope,
    PolicyOut,
    PolicySimulateRequest,
    PolicySimulateResponse,
    ToolInvokeRequest,
    ToolInvokeResponse,
    ToolOut,
    ToolPage,
)
from agentic.core.errors import AppError
from agentic.core.observability.context import current_trace_id
from agentic.policy.pdp import tool_policy_input
from agentic.identity.auth import Principal
from agentic.identity.rbac import allowed_classifications

router = APIRouter(prefix="/v1", tags=["Tools and MCP registry"])
policy_router = APIRouter(prefix="/v1/policies", tags=["Policy"])

POLICY_RULES = [
    {"id": "tenant_mismatch", "description": "Caller and resource must belong to the same tenant.", "applies_to": "tool.invoke, knowledge.read"},
    {"id": "tool_disabled", "description": "A tool disabled for the tenant is never callable.", "applies_to": "tool.invoke, tool.discover"},
    {"id": "untrusted_tool", "description": "Tools from untrusted sources are denied.", "applies_to": "tool.invoke"},
    {"id": "missing_permissions", "description": "Caller must hold every permission the tool requires.", "applies_to": "tool.invoke, tool.discover"},
    {"id": "classification_not_permitted", "description": "Documents above the caller's clearance are denied.", "applies_to": "knowledge.read"},
    {"id": "approval_required", "description": "Side-effecting tools need a human approval before execution.", "applies_to": "tool.invoke"},
    {"id": "high_impact_requires_platform_admin", "description": "Destructive or financial actions require platform_admin and approval.", "applies_to": "tool.invoke"},
    {"id": "policy_unavailable", "description": "If OPA cannot answer, the decision is deny (fail closed).", "applies_to": "all"},
]

_EXPLAIN = {
    "tenant_mismatch": "The caller belongs to a different tenant than the resource.",
    "tool_disabled": "The tool is disabled for this tenant.",
    "untrusted_tool": "The tool comes from an untrusted source.",
    "missing_permissions": "The caller's roles do not grant a permission the tool requires.",
    "classification_not_permitted": "The document classification is above the caller's clearance.",
    "approval_required": "This action has side effects and needs a human approval first.",
    "high_impact_requires_platform_admin": "Destructive or financial actions need platform_admin.",
    "high_impact_requires_approval": "Destructive or financial actions need approval.",
    "policy_unavailable": "The policy engine did not answer, so the request is denied.",
}


@router.get("/tools", response_model=ToolPage, summary="List registered tools for the tenant",
            description="Every tool in the MCP manifest with its effective enablement for the caller's tenant.")
def list_tools(limit: int = Query(50, ge=1, le=100), principal: Principal = Depends(require("tools:read"))) -> dict:
    tools = get_container().registry.effective(principal.tenant_id)
    return {"items": tools[:limit], "next_cursor": None}


@router.post("/tools/{name}/enable", response_model=ToolOut, summary="Enable a tool for the tenant")
def enable_tool(name: str, principal: Principal = Depends(require("tools:manage"))) -> dict:
    c = get_container()
    tool = c.registry.set_enabled(principal.tenant_id, name, True, principal.user_id)
    c.audit.record(tenant_id=principal.tenant_id, actor_id=principal.user_id, action="tool.enabled",
                   resource_type="tool", resource_id=name, trace_id=current_trace_id(), event={})
    return tool


@router.post("/tools/{name}/disable", response_model=ToolOut, summary="Disable a tool for the tenant",
             description="A disabled tool is denied immediately, including to agents that already listed it.")
def disable_tool(name: str, principal: Principal = Depends(require("tools:manage"))) -> dict:
    c = get_container()
    tool = c.registry.set_enabled(principal.tenant_id, name, False, principal.user_id)
    c.audit.record(tenant_id=principal.tenant_id, actor_id=principal.user_id, action="tool.disabled",
                   resource_type="tool", resource_id=name, trace_id=current_trace_id(), event={})
    return tool


@router.post(
    "/tools/{name}/invoke",
    response_model=ToolInvokeResponse,
    summary="Invoke a tool directly (testing and administration)",
    description=(
        "Runs the full gateway path: schema validation, OPA decision, approval check, timeout, output validation and "
        "audit. A side-effecting tool returns status approval_required and does not execute."
    ),
    responses={400: {"model": ErrorEnvelope, "description": "Arguments fail the input schema"},
               404: {"model": ErrorEnvelope}},
    dependencies=[Depends(enforce_rate_limit)],
)
def invoke_tool(name: str, body: ToolInvokeRequest, principal: Principal = Depends(require("tools:invoke"))) -> dict:
    c = get_container()
    ctx = RunContext(
        tenant_id=principal.tenant_id, actor_id=principal.user_id, roles=principal.roles,
        permissions=principal.permissions, allowed_classifications=tuple(allowed_classifications(principal.roles)),
        trace_id=current_trace_id(),
    )
    outcome = c.gateway.invoke(ctx, name, body.arguments)
    return outcome.as_dict()


@router.get("/tools/invocations", summary="Immutable tool invocation log (paged)")
def list_invocations(limit: int = Query(50, ge=1, le=100), cursor: str | None = None,
                     principal: Principal = Depends(require("tools:read"))) -> dict:
    c = get_container()
    params: list[Any] = [principal.tenant_id]
    where = "tenant_id = %s"
    if cursor:
        started, row_id = decode_cursor(cursor)
        where += " AND (started_at, id) < (%s, %s)"
        params += [started, row_id]
    rows = c.db.fetch_all(
        f"""SELECT id, tool_name, tool_version, status, policy_decision_id, duration_ms, started_at, completed_at, actor_id
            FROM tool_invocations WHERE {where} ORDER BY started_at DESC, id DESC LIMIT %s""",
        params + [limit + 1],
    )
    items = rows[:limit]
    nxt = encode_cursor(items[-1]["started_at"], items[-1]["id"]) if len(rows) > limit and items else None
    return {"items": items, "next_cursor": nxt}


# ---- policy ----------------------------------------------------------------
@policy_router.get("", response_model=PolicyOut, summary="Policy bundle and engine status",
                   description="The active OPA bundle version, its rule catalogue, and whether the decision point is reachable.")
def policy_info(principal: Principal = Depends(require("policies:read"))) -> dict:
    c = get_container()
    ok = getattr(c.pdp, "health", lambda: False)()
    return {"bundle": "platform.authz", "version": "2026.12.1", "engine": "opa",
            "backend_status": "available" if ok else "unavailable", "rules": POLICY_RULES}


@policy_router.post("/simulate", response_model=PolicySimulateResponse, summary="Simulate a policy decision",
                    description="Evaluates a hypothetical request with the same OPA bundle and explains each reason. Nothing is executed or recorded.")
def simulate(body: PolicySimulateRequest, principal: Principal = Depends(require("policies:read"))) -> dict:
    c = get_container()
    roles = tuple(body.subject_roles)
    from agentic.identity.rbac import permissions_for

    permissions = permissions_for(roles)
    if body.action == "knowledge.read":
        policy_input = tool_policy_input(
            action="knowledge.read", tenant_id=principal.tenant_id, user_id=principal.user_id, roles=roles,
            permissions=permissions, allowed_classifications=allowed_classifications(roles),
            classification=body.resource)
    else:
        tool = c.registry.get(principal.tenant_id, body.resource)
        if body.risk:
            tool = dict(tool, risk=body.risk)
        policy_input = tool_policy_input(
            action=body.action, tenant_id=principal.tenant_id, user_id=principal.user_id, roles=roles,
            permissions=permissions, allowed_classifications=allowed_classifications(roles), tool=tool,
            approved=body.approved)
    decision = c.pdp.decide(policy_input)
    explanation = " ".join(_EXPLAIN.get(r, r) for r in decision.reasons) or "All checks passed."
    if decision.allow:
        explanation = "Allowed: " + explanation
    return {"decision": decision.decision, "policy_version": decision.policy_version,
            "reasons": list(decision.reasons), "explanation": explanation}


@policy_router.get("/decisions", summary="Recorded policy decisions (paged)")
def decisions(limit: int = Query(50, ge=1, le=100), cursor: str | None = None,
              principal: Principal = Depends(require("policies:read"))) -> dict:
    c = get_container()
    params: list[Any] = [principal.tenant_id]
    where = "tenant_id = %s"
    if cursor:
        created, row_id = decode_cursor(cursor)
        where += " AND (created_at, id) < (%s, %s)"
        params += [created, row_id]
    rows = c.db.fetch_all(
        f"""SELECT id, subject, action, resource, decision, policy_version, reason, created_at
            FROM policy_decisions WHERE {where} ORDER BY created_at DESC, id DESC LIMIT %s""",
        params + [limit + 1],
    )
    items = rows[:limit]
    nxt = encode_cursor(items[-1]["created_at"], items[-1]["id"]) if len(rows) > limit and items else None
    return {"items": items, "next_cursor": nxt}

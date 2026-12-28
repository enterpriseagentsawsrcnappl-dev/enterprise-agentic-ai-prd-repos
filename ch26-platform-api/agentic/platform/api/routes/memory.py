"""Agent memory API (PRD-008): list, add semantic facts, export, erase, and tenant on/off switch."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from agentic.platform.api.deps import get_container, require
from agentic.platform.api.schemas import DeletedCount, ErrorEnvelope, MemoryCreate, MemoryExport, MemoryOut, MemoryPage, MemorySettings
from agentic.core.errors import AppError
from agentic.core.observability.context import current_trace_id
from agentic.identity.auth import Principal

router = APIRouter(prefix="/v1/memory", tags=["Agent memory"])


def _may_access_principal(principal: Principal, principal_id: str) -> None:
    """Users manage their own memory; operators with governance:read or memory:write manage anyone's."""
    if principal_id == principal.user_id or principal.has("governance:read") or principal.has("memory:write"):
        return
    raise AppError(403, "FORBIDDEN", "You may only access your own memory")


@router.get("", response_model=MemoryPage, summary="List memory records",
            description="Scoped to the tenant. Without governance:read, results are limited to the caller's own memory.")
def list_memory(principal_id: str | None = None, memory_type: str | None = Query(None, pattern="^(short_term|episodic|semantic|procedural)$"),
                limit: int = Query(20, ge=1, le=100), cursor: str | None = None,
                principal: Principal = Depends(require("memory:read"))) -> dict:
    if principal_id:
        _may_access_principal(principal, principal_id)
    elif not principal.has("governance:read"):
        principal_id = principal.user_id
    return get_container().memory.list(tenant_id=principal.tenant_id, principal_id=principal_id,
                                       memory_type=memory_type, limit=limit, cursor=cursor)


@router.post("", response_model=MemoryOut, status_code=201, summary="Write a semantic or procedural memory",
             description="Content is redacted (national-id and email patterns) before storage. Provenance is required.",
             responses={403: {"model": ErrorEnvelope, "description": "Memory disabled for the tenant"}})
def create_memory(body: MemoryCreate, principal: Principal = Depends(require("memory:write"))) -> dict:
    c = get_container()
    if "fact" not in body.content or not isinstance(body.content["fact"], str):
        raise AppError(422, "VALIDATION_ERROR", "content.fact must be a string")
    if not {"source", "confidence"} <= set(body.provenance):
        raise AppError(422, "VALIDATION_ERROR", "provenance requires source and confidence")
    row = c.memory.write(tenant_id=principal.tenant_id, principal_id=body.principal_id, agent_id=None,
                         memory_type=body.memory_type, content=body.content, provenance=body.provenance)
    c.audit.record(tenant_id=principal.tenant_id, actor_id=principal.user_id, action="memory.written",
                   resource_type="memory", resource_id=str(row["id"]), trace_id=current_trace_id(),
                   event={"principal_id": body.principal_id, "memory_type": body.memory_type})
    return row


@router.get("/principals/{principal_id}/export", response_model=MemoryExport,
            summary="Export all memory for a principal", description="Subject access request: every record in this tenant.")
def export_memory(principal_id: str, principal: Principal = Depends(require("memory:read"))) -> dict:
    c = get_container()
    _may_access_principal(principal, principal_id)
    records = c.memory.export(principal.tenant_id, principal_id)
    c.audit.record(tenant_id=principal.tenant_id, actor_id=principal.user_id, action="memory.exported",
                   resource_type="memory", resource_id=principal_id, trace_id=current_trace_id(),
                   event={"records": len(records)})
    return {"principal_id": principal_id, "records": records}


@router.delete("/principals/{principal_id}", response_model=DeletedCount, summary="Erase all memory for a principal",
               description="Right to erasure: removes every searchable record immediately and writes an audit event.")
def erase_memory(principal_id: str, principal: Principal = Depends(require("memory:read"))) -> dict:
    c = get_container()
    _may_access_principal(principal, principal_id)
    deleted = c.memory.delete_principal(principal.tenant_id, principal_id)
    c.audit.record(tenant_id=principal.tenant_id, actor_id=principal.user_id, action="memory.erased",
                   resource_type="memory", resource_id=principal_id, trace_id=current_trace_id(),
                   event={"deleted": deleted})
    return {"deleted": deleted}


@router.get("/settings", response_model=MemorySettings, summary="Tenant memory switch")
def get_settings(principal: Principal = Depends(require("memory:read"))) -> dict:
    return {"enabled": get_container().memory.enabled(principal.tenant_id)}


@router.put("/settings", response_model=MemorySettings, summary="Enable or disable memory for the tenant",
            description="When disabled: no recall and no writes for any agent in the tenant. Requires tenants:manage.")
def put_settings(body: MemorySettings, principal: Principal = Depends(require("tenants:manage"))) -> dict:
    c = get_container()
    enabled = c.memory.set_enabled(principal.tenant_id, body.enabled)
    c.audit.record(tenant_id=principal.tenant_id, actor_id=principal.user_id, action="memory.setting_changed",
                   resource_type="tenant", resource_id=principal.tenant_id, trace_id=current_trace_id(),
                   event={"enabled": enabled})
    return {"enabled": enabled}

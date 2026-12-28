"""Enterprise connectors (PRD-014): configure, test, enable, disable and sync. Plus the public sample feed."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from agentic.platform.api.deps import get_container, require
from agentic.platform.api.schemas import ConnectorCreate, ConnectorOut, ConnectorPage, ConnectorSyncResponse, ErrorEnvelope
from agentic.core.observability.context import current_trace_id
from agentic.identity.auth import Principal

router = APIRouter(prefix="/v1/connectors", tags=["Connectors"])


@router.get("/sample-feed", summary="Synthetic public feed used by the demo http_json connector",
            description="Public, synthetic data only. Lets the connector framework be exercised end to end without an external system.")
def sample_feed() -> JSONResponse:
    # Same samples directory the demo seed reads (settings.samples_dir), not a path relative to this file.
    path = Path(get_container().settings.samples_dir) / "feed.json"
    return JSONResponse(content=json.loads(path.read_text()))


@router.get("", response_model=ConnectorPage, summary="List connectors")
def list_connectors(limit: int = Query(20, ge=1, le=100), principal: Principal = Depends(require("connectors:manage"))) -> dict:
    return {"items": get_container().connectors.list(principal.tenant_id)[:limit], "next_cursor": None}


@router.post("", response_model=ConnectorOut, status_code=201, summary="Configure a connector",
             description="Egress is checked at creation: the host must be allowlisted and must not resolve to a private address.",
             responses={422: {"model": ErrorEnvelope, "description": "Egress denied or invalid configuration"}})
def create_connector(body: ConnectorCreate, principal: Principal = Depends(require("connectors:manage"))) -> dict:
    c = get_container()
    row = c.connectors.create(principal.tenant_id, body.name, body.config.model_dump(), str(body.collection_id))
    c.audit.record(tenant_id=principal.tenant_id, actor_id=principal.user_id, action="connector.created",
                   resource_type="connector", resource_id=str(row["id"]), trace_id=current_trace_id(), event={"kind": body.kind})
    return row


@router.post("/{connector_id}/test", response_model=ConnectorOut, summary="Test connectivity and record health")
def test_connector(connector_id: str, principal: Principal = Depends(require("connectors:manage"))) -> dict:
    return get_container().connectors.test(principal.tenant_id, connector_id)


@router.post("/{connector_id}/enable", response_model=ConnectorOut, summary="Enable (requires a passing test)")
def enable_connector(connector_id: str, principal: Principal = Depends(require("connectors:manage"))) -> dict:
    c = get_container()
    row = c.connectors.set_enabled(principal.tenant_id, connector_id, True)
    c.audit.record(tenant_id=principal.tenant_id, actor_id=principal.user_id, action="connector.enabled",
                   resource_type="connector", resource_id=connector_id, trace_id=current_trace_id(), event={})
    return row


@router.post("/{connector_id}/disable", response_model=ConnectorOut, summary="Disable a connector")
def disable_connector(connector_id: str, principal: Principal = Depends(require("connectors:manage"))) -> dict:
    c = get_container()
    row = c.connectors.set_enabled(principal.tenant_id, connector_id, False)
    c.audit.record(tenant_id=principal.tenant_id, actor_id=principal.user_id, action="connector.disabled",
                   resource_type="connector", resource_id=connector_id, trace_id=current_trace_id(), event={})
    return row


@router.post("/{connector_id}/sync", response_model=ConnectorSyncResponse, summary="Incremental sync",
             description="Ingests items newer than the stored cursor through the knowledge pipeline. Idempotent: unchanged items are skipped by checksum.")
def sync_connector(connector_id: str, principal: Principal = Depends(require("connectors:manage"))) -> dict:
    c = get_container()
    result = c.connectors.sync(principal.tenant_id, principal.user_id, connector_id)
    c.audit.record(tenant_id=principal.tenant_id, actor_id=principal.user_id, action="connector.synced",
                   resource_type="connector", resource_id=connector_id, trace_id=current_trace_id(),
                   event={"items_ingested": result["items_ingested"]})
    return result

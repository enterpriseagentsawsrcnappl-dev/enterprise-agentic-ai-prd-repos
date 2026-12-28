"""Connector framework (PRD-014) with one implemented kind: http_json.

A connector has typed configuration (base_url, path, allowlisted_hosts), no secrets in its
row, a health test, an enable/disable switch and an incremental sync with a checkpoint
cursor. Ingestion goes through the same KnowledgeService pipeline as uploads, so documents
from connectors get classification, chunking and tenant isolation for free.

Egress control: the request host must be on the allowlist, and resolved addresses must not
be private, loopback or link-local unless ALLOW_PRIVATE_EGRESS is set (demo compose only).
"""

from __future__ import annotations

import ipaddress
import json
import socket
from typing import Any
from urllib.parse import urlparse

import httpx
from psycopg.types.json import Jsonb

from agentic.core.config import Settings
from agentic.core.db import Database
from agentic.core.errors import AppError
from agentic.knowledge.service import KnowledgeService
from agentic.core.observability.logging import get_logger

log = get_logger(__name__)
KIND = "http_json"


def _resolve_is_private(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return True  # unresolvable hosts are refused
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
            return True
    return False


def _resolves_to_link_local(host: str) -> bool:
    """Link-local addresses (including cloud metadata 169.254.169.254) are refused in every environment."""
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    return any(ipaddress.ip_address(i[4][0]).is_link_local for i in infos)


def check_destination(url: str, allowlist: list[str], settings: Settings) -> None:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if _resolves_to_link_local(host):
        raise AppError(422, "EGRESS_DENIED", "Link-local and metadata addresses are never allowed")
    if parsed.scheme not in ("https", "http"):
        raise AppError(422, "EGRESS_DENIED", "Only http(s) connector endpoints are allowed")
    if parsed.scheme == "http" and not settings.allow_private_egress:
        raise AppError(422, "EGRESS_DENIED", "Plain http connector endpoints are not allowed")
    if host not in {h.lower() for h in allowlist}:
        raise AppError(422, "EGRESS_DENIED", "Connector host is not on its allowlist")
    if not settings.allow_private_egress and _resolve_is_private(host):
        raise AppError(422, "EGRESS_DENIED", "Connector host resolves to a private address")


class ConnectorService:
    def __init__(self, db: Database, knowledge: KnowledgeService, settings: Settings) -> None:
        self._db = db
        self._knowledge = knowledge
        self._settings = settings

    _COLUMNS = "id, name, kind, status, config, collection_id, last_health, last_sync, created_at"

    def list(self, tenant_id: str) -> list[dict[str, Any]]:
        return self._db.fetch_all(f"SELECT {self._COLUMNS} FROM connectors WHERE tenant_id = %s ORDER BY name",
                                  (tenant_id,))

    def get(self, tenant_id: str, connector_id: str) -> dict[str, Any]:
        row = self._db.fetch_one(f"SELECT {self._COLUMNS} FROM connectors WHERE tenant_id = %s AND id = %s",
                                 (tenant_id, connector_id))
        if row is None:
            raise AppError(404, "NOT_FOUND", "Connector not found")
        return row

    def create(self, tenant_id: str, name: str, config: dict[str, Any], collection_id: str) -> dict[str, Any]:
        self._knowledge.get_collection(tenant_id, collection_id)
        allowlist = config.get("allowlisted_hosts", [])
        if not allowlist:
            raise AppError(422, "VALIDATION_ERROR", "allowlisted_hosts must list at least one host")
        url = f"{config['base_url'].rstrip('/')}{config['path']}"
        check_destination(url, allowlist, self._settings)
        count = self._db.fetch_one("SELECT count(*) AS n FROM connectors WHERE tenant_id = %s", (tenant_id,))
        if count and count["n"] >= 5:
            raise AppError(429, "QUOTA_EXCEEDED", "Connector quota reached for this tenant")
        row = self._db.fetch_one(
            """
            INSERT INTO connectors (tenant_id, name, kind, config, collection_id)
            VALUES (%s, %s, %s, %s, %s) ON CONFLICT (tenant_id, name) DO NOTHING RETURNING id
            """,
            (tenant_id, name, KIND, Jsonb(config), collection_id),
        )
        if row is None:
            raise AppError(409, "CONFLICT", f"A connector named '{name}' already exists")
        return self.get(tenant_id, str(row["id"]))

    def _fetch(self, connector: dict[str, Any]) -> list[dict[str, Any]]:
        cfg = connector["config"]
        url = f"{cfg['base_url'].rstrip('/')}{cfg['path']}"
        check_destination(url, cfg["allowlisted_hosts"], self._settings)
        with httpx.Client(timeout=5.0, follow_redirects=False) as client:
            response = client.get(url, headers={"Accept": "application/json"})
        if response.status_code != 200:
            raise AppError(502, "UPSTREAM_ERROR", f"Connector endpoint returned HTTP {response.status_code}")
        payload = response.json()
        items = payload.get("items") if isinstance(payload, dict) else payload
        if not isinstance(items, list):
            raise AppError(502, "UPSTREAM_ERROR", "Connector response must be a list or {items: [...]}")
        return items[:200]

    def test(self, tenant_id: str, connector_id: str) -> dict[str, Any]:
        connector = self.get(tenant_id, connector_id)
        try:
            items = self._fetch(connector)
            health = {"ok": True, "checked_at": _now(), "message": f"{len(items)} items reachable"}
            status = "enabled" if connector["status"] == "enabled" else "configured"
        except (AppError, httpx.HTTPError) as exc:
            code = exc.code if isinstance(exc, AppError) else "NETWORK_ERROR"
            health = {"ok": False, "checked_at": _now(), "message": code}
            status = "error"
        self._db.execute(
            "UPDATE connectors SET last_health = %s, status = %s, updated_at = now() WHERE id = %s",
            (Jsonb(health), status, connector_id),
        )
        return self.get(tenant_id, connector_id)

    def set_enabled(self, tenant_id: str, connector_id: str, enabled: bool) -> dict[str, Any]:
        connector = self.get(tenant_id, connector_id)
        if enabled and (connector["last_health"] is None or not connector["last_health"].get("ok")):
            raise AppError(409, "CONFLICT", "Run a successful connector test before enabling")
        status = "enabled" if enabled else "disabled"
        self._db.execute("UPDATE connectors SET status = %s, updated_at = now() WHERE id = %s", (status, connector_id))
        return self.get(tenant_id, connector_id)

    def sync(self, tenant_id: str, actor_id: str, connector_id: str) -> dict[str, Any]:
        connector = self.get(tenant_id, connector_id)
        if connector["status"] != "enabled":
            raise AppError(409, "CONFLICT", "Connector must be enabled before sync")
        checkpoint = (connector["last_sync"] or {}).get("cursor")
        items = self._fetch(connector)
        if checkpoint:
            items = [i for i in items if str(i.get("updated_at", "")) > checkpoint]
        ingested = 0
        cursor = checkpoint
        for item in items:
            body = f"{item.get('title', '')}\n\n{item.get('body', '')}".strip()
            if not body:
                continue
            doc, created = self._knowledge.ingest(
                tenant_id=tenant_id, actor_id=actor_id, collection_id=str(connector["collection_id"]),
                file_name=f"{item.get('id', 'item')}.md", data=body.encode(),
                source_uri=f"connector://{connector['name']}/{item.get('id', '')}",
            )
            ingested += 1 if created else 0
            if item.get("updated_at") and (cursor is None or str(item["updated_at"]) > cursor):
                cursor = str(item["updated_at"])
        last_sync = {"at": _now(), "items_ingested": ingested, "cursor": cursor}
        self._db.execute("UPDATE connectors SET last_sync = %s, updated_at = now() WHERE id = %s",
                         (Jsonb(last_sync), connector_id))
        return {"connector": self.get(tenant_id, connector_id), "items_ingested": ingested, "cursor": cursor}


def _now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()


def load_sample_feed(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)

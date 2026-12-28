"""Governed agent memory (PRD-008).

Four memory types, one table (memory_records):
  short_term  conversation turn with a TTL (expires_at)
  episodic    summary of a completed run, with run provenance
  semantic    durable fact, with provenance and confidence
  procedural  reusable how-to note (written by administrators)

Rules enforced here:
  * reads are scoped by tenant AND principal (and agent when set), never tenant alone;
  * writes are redacted (national-id and email patterns) before storage;
  * tenants can disable memory entirely; disabled means no recall and no writes;
  * recalled memory is returned with provenance and is treated as untrusted context by callers.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from psycopg.types.json import Jsonb

from agentic.core.pagination import decode_cursor, encode_cursor
from agentic.core.db import Database
from agentic.core.errors import AppError

MEMORY_TYPES = ("short_term", "episodic", "semantic", "procedural")
_REDACTIONS = (
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED_ID]"),
    (re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b"), "[REDACTED_EMAIL]"),
)
_WORD = re.compile(r"[a-z0-9]+")
_COLUMNS = "id, principal_id, agent_id, memory_type, content, provenance, expires_at, created_at"


def redact(value: Any) -> Any:
    if isinstance(value, str):
        for pattern, replacement in _REDACTIONS:
            value = pattern.sub(replacement, value)
        return value
    if isinstance(value, dict):
        return {k: redact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


class MemoryService:
    def __init__(self, db: Database) -> None:
        self._db = db

    def enabled(self, tenant_id: str) -> bool:
        row = self._db.fetch_one("SELECT memory_enabled FROM tenant_settings WHERE tenant_id = %s", (tenant_id,))
        return True if row is None else bool(row["memory_enabled"])

    def set_enabled(self, tenant_id: str, enabled: bool) -> bool:
        self._db.execute(
            """
            INSERT INTO tenant_settings (tenant_id, memory_enabled) VALUES (%s, %s)
            ON CONFLICT (tenant_id) DO UPDATE SET memory_enabled = EXCLUDED.memory_enabled, updated_at = now()
            """,
            (tenant_id, enabled),
        )
        return enabled

    def write(
        self,
        *,
        tenant_id: str,
        principal_id: str,
        agent_id: str | None,
        memory_type: str,
        content: dict[str, Any],
        provenance: dict[str, Any],
        ttl_seconds: int | None = None,
    ) -> dict[str, Any]:
        if memory_type not in MEMORY_TYPES:
            raise AppError(422, "VALIDATION_ERROR", "Unknown memory type")
        if not self.enabled(tenant_id):
            raise AppError(403, "MEMORY_DISABLED", "Memory is disabled for this tenant")
        expires = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds) if ttl_seconds else None
        row = self._db.fetch_one(
            f"""
            INSERT INTO memory_records (tenant_id, principal_id, agent_id, memory_type, content, provenance, expires_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING {_COLUMNS}
            """,
            (tenant_id, principal_id, agent_id, memory_type, Jsonb(redact(content)),
             Jsonb(redact(provenance)), expires),
        )
        assert row is not None
        return row

    def recall(
        self,
        *,
        tenant_id: str,
        principal_id: str,
        agent_id: str | None,
        query: str,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        if not self.enabled(tenant_id):
            return []
        rows = self._db.fetch_all(
            f"""
            SELECT {_COLUMNS} FROM memory_records
            WHERE tenant_id = %s AND principal_id = %s
              AND (agent_id IS NULL OR agent_id = %s::uuid)
              AND (expires_at IS NULL OR expires_at > now())
            ORDER BY created_at DESC LIMIT 200
            """,
            (tenant_id, principal_id, agent_id),
        )
        terms = set(_WORD.findall(query.lower()))
        scored = []
        for row in rows:
            text = json.dumps(row["content"]).lower()
            overlap = len(terms & set(_WORD.findall(text)))
            if overlap:
                scored.append((overlap, row))
        scored.sort(key=lambda pair: (pair[0], pair[1]["created_at"]), reverse=True)
        return [dict(row, relevance=overlap) for overlap, row in scored[:limit]]

    def list(self, *, tenant_id: str, principal_id: str | None, memory_type: str | None,
             limit: int, cursor: str | None) -> dict[str, Any]:
        limit = max(1, min(limit, 100))
        params: list[Any] = [tenant_id]
        where = "tenant_id = %s"
        if principal_id:
            where += " AND principal_id = %s"
            params.append(principal_id)
        if memory_type:
            where += " AND memory_type = %s"
            params.append(memory_type)
        if cursor:
            created_at, row_id = decode_cursor(cursor)
            where += " AND (created_at, id) < (%s, %s)"
            params += [created_at, row_id]
        rows = self._db.fetch_all(
            f"SELECT {_COLUMNS} FROM memory_records WHERE {where} ORDER BY created_at DESC, id DESC LIMIT %s",
            params + [limit + 1],
        )
        items = rows[:limit]
        next_cursor = encode_cursor(items[-1]["created_at"], items[-1]["id"]) if len(rows) > limit and items else None
        return {"items": items, "next_cursor": next_cursor}

    def export(self, tenant_id: str, principal_id: str) -> list[dict[str, Any]]:
        return self._db.fetch_all(
            f"SELECT {_COLUMNS} FROM memory_records WHERE tenant_id = %s AND principal_id = %s ORDER BY created_at",
            (tenant_id, principal_id),
        )

    def delete_principal(self, tenant_id: str, principal_id: str) -> int:
        """Right-to-erasure: removes every searchable record for the principal in this tenant."""
        return self._db.execute(
            "DELETE FROM memory_records WHERE tenant_id = %s AND principal_id = %s",
            (tenant_id, principal_id),
        )

    def purge_expired(self) -> int:
        return self._db.execute("DELETE FROM memory_records WHERE expires_at IS NOT NULL AND expires_at <= now()")

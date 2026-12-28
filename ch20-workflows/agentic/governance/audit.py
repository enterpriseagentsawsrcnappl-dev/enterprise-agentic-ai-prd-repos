"""Audit log (security baseline: audit records for authentication, policy, tool and admin actions).

Records are append-only from the application's point of view: there is no update or
delete path in this module. Event payloads carry identifiers, digests and decisions,
never prompts, documents or secrets.
"""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from agentic.core.db import Database
from agentic.core.pagination import decode_cursor, encode_cursor


class AuditLog:
    def __init__(self, db: Database) -> None:
        self._db = db

    def record(
        self,
        *,
        tenant_id: str | None,
        actor_id: str | None,
        action: str,
        resource_type: str,
        resource_id: str | None,
        trace_id: str | None,
        event: dict[str, Any] | None = None,
    ) -> None:
        self._db.execute(
            """
            INSERT INTO audit_events (tenant_id, actor_id, action, resource_type, resource_id, trace_id, event)
            VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
            """,
            (tenant_id, actor_id, action, resource_type, resource_id, trace_id, json.dumps(event or {}, default=str)),
        )

    def list(self, tenant_id: str, limit: int = 50, cursor: str | None = None) -> dict[str, Any]:
        limit = max(1, min(limit, 200))
        params: list[Any] = [tenant_id]
        where = "tenant_id = %s"
        if cursor:
            created_at, row_id = decode_cursor(cursor)
            where += " AND (created_at, id) < (%s, %s)"
            params += [created_at, row_id]
        rows = self._db.fetch_all(
            f"""
            SELECT id, actor_id, action, resource_type, resource_id, trace_id, created_at, event
            FROM audit_events WHERE {where}
            ORDER BY created_at DESC, id DESC LIMIT %s
            """,
            params + [limit + 1],
        )
        page = rows[:limit]
        next_cursor = encode_cursor(page[-1]["created_at"], page[-1]["id"]) if len(rows) > limit and page else None
        return {"items": page, "next_cursor": next_cursor}

    def export_csv(self, tenant_id: str, limit: int = 5000) -> str:
        rows = self._db.fetch_all(
            """
            SELECT created_at, actor_id, action, resource_type, resource_id, trace_id, event
            FROM audit_events WHERE tenant_id = %s ORDER BY created_at DESC LIMIT %s
            """,
            (tenant_id, limit),
        )
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["created_at", "actor_id", "action", "resource_type", "resource_id", "trace_id", "event"])
        for r in rows:
            writer.writerow([r["created_at"].isoformat(), r["actor_id"], r["action"], r["resource_type"],
                             r["resource_id"], r["trace_id"], json.dumps(r["event"], default=str)])
        return buffer.getvalue()

"""Human approval tasks (PRD-003): created by a graph gate, decided by an authorised human, expiring.

Creation is idempotent per (run_id, gate_key): when a graph resumes and re-enters its gate,
it finds the existing row instead of opening a second approval.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from agentic.core.pagination import decode_cursor, encode_cursor
from agentic.core.db import Database
from agentic.core.errors import AppError

_COLUMNS = ("id, run_id, tool_name, risk, arguments, status, requested_by, decided_by, decided_at, "
            "reason, expires_at, created_at")


class ApprovalService:
    def __init__(self, db: Database, ttl_minutes: int) -> None:
        self._db = db
        self._ttl = ttl_minutes

    def get_or_create(
        self,
        *,
        tenant_id: str,
        run_id: str,
        gate_key: str,
        tool_name: str,
        risk: str,
        arguments: dict[str, Any],
        requested_by: str,
    ) -> tuple[dict[str, Any], bool]:
        expires = datetime.now(timezone.utc) + timedelta(minutes=self._ttl)
        row = self._db.fetch_one(
            f"""
            INSERT INTO approvals (tenant_id, run_id, gate_key, tool_name, risk, arguments, requested_by, expires_at)
            VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s, %s)
            ON CONFLICT (run_id, gate_key) DO NOTHING
            RETURNING {_COLUMNS}
            """,
            (tenant_id, run_id, gate_key, tool_name, risk, json.dumps(arguments, default=str), requested_by, expires),
        )
        if row is not None:
            return row, True
        existing = self._db.fetch_one(
            f"SELECT {_COLUMNS} FROM approvals WHERE run_id = %s AND gate_key = %s", (run_id, gate_key)
        )
        assert existing is not None
        return existing, False

    def get(self, tenant_id: str, approval_id: str) -> dict[str, Any]:
        row = self._db.fetch_one(f"SELECT {_COLUMNS} FROM approvals WHERE tenant_id = %s AND id = %s",
                                 (tenant_id, approval_id))
        if row is None:
            raise AppError(404, "NOT_FOUND", "Approval not found")
        return row

    def list(self, tenant_id: str, status: str | None, limit: int, cursor: str | None) -> dict[str, Any]:
        limit = max(1, min(limit, 100))
        params: list[Any] = [tenant_id]
        where = "tenant_id = %s"
        if status:
            where += " AND status = %s"
            params.append(status)
        if cursor:
            created_at, row_id = decode_cursor(cursor)
            where += " AND (created_at, id) < (%s, %s)"
            params += [created_at, row_id]
        rows = self._db.fetch_all(
            f"SELECT {_COLUMNS} FROM approvals WHERE {where} ORDER BY created_at DESC, id DESC LIMIT %s",
            params + [limit + 1],
        )
        items = rows[:limit]
        next_cursor = encode_cursor(items[-1]["created_at"], items[-1]["id"]) if len(rows) > limit and items else None
        return {"items": items, "next_cursor": next_cursor}

    def decide(self, *, tenant_id: str, approval_id: str, decided_by: str, decision: str, reason: str | None) -> dict[str, Any]:
        if decision not in ("approve", "reject"):
            raise AppError(422, "VALIDATION_ERROR", "decision must be 'approve' or 'reject'")
        current = self.get(tenant_id, approval_id)
        if current["status"] != "pending":
            raise AppError(409, "CONFLICT", f"Approval is already {current['status']}")
        if current["expires_at"] <= datetime.now(timezone.utc):
            self._db.execute("UPDATE approvals SET status = 'expired' WHERE id = %s", (approval_id,))
            raise AppError(409, "APPROVAL_EXPIRED", "The approval window has expired")
        new_status = "approved" if decision == "approve" else "rejected"
        row = self._db.fetch_one(
            f"""
            UPDATE approvals SET status = %s, decided_by = %s, decided_at = now(), reason = %s
            WHERE id = %s AND status = 'pending' RETURNING {_COLUMNS}
            """,
            (new_status, decided_by, reason, approval_id),
        )
        if row is None:
            raise AppError(409, "CONFLICT", "Approval was decided concurrently")
        return row

"""Run event store: the event envelope (docs/architecture/api-conventions.md) persisted per run.

`seq` is the SSE cursor. Clients resume with ?after=<seq> (Last-Event-ID semantics), so a
dropped connection never loses events. Terminal events end a stream.
"""

from __future__ import annotations

import json
from typing import Any

from agentic.core.db import Database

TERMINAL = frozenset({"run.succeeded", "run.failed", "run.cancelled"})
TERMINAL_STATUSES = frozenset({"succeeded", "failed", "cancelled"})


class EventStore:
    def __init__(self, db: Database) -> None:
        self._db = db

    def emit(self, *, tenant_id: str, run_id: str, trace_id: str, event_type: str, data: dict[str, Any]) -> None:
        self._db.execute(
            """
            INSERT INTO run_events (tenant_id, run_id, event_type, trace_id, data)
            VALUES (%s, %s, %s, %s, %s::jsonb)
            """,
            (tenant_id, run_id, event_type, trace_id, json.dumps(data, default=str)),
        )

    def list(self, *, tenant_id: str, run_id: str, after: int = 0, limit: int = 200) -> list[dict[str, Any]]:
        rows = self._db.fetch_all(
            """
            SELECT seq, event_id, event_type, schema_version, occurred_at, tenant_id, trace_id, data
            FROM run_events
            WHERE tenant_id = %s AND run_id = %s AND seq > %s
            ORDER BY seq ASC LIMIT %s
            """,
            (tenant_id, run_id, after, max(1, min(limit, 500))),
        )
        return [self._envelope(r, run_id) for r in rows]

    @staticmethod
    def _envelope(row: dict[str, Any], run_id: str) -> dict[str, Any]:
        return {
            "seq": int(row["seq"]),
            "event_id": str(row["event_id"]),
            "event_type": row["event_type"],
            "schema_version": row["schema_version"],
            "occurred_at": row["occurred_at"].isoformat(),
            "tenant_id": str(row["tenant_id"]),
            "trace_id": row["trace_id"],
            "subject": f"agent-run/{run_id}",
            "data": row["data"],
        }

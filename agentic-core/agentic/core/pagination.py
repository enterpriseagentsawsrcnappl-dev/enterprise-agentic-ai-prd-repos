"""Keyset (cursor) pagination helpers. Cursors are opaque to clients (api-conventions.md)."""

from __future__ import annotations

import base64
import json
from datetime import datetime
from typing import Any
from uuid import UUID

from agentic.core.errors import AppError


def encode_cursor(created_at: datetime, row_id: Any) -> str:
    raw = json.dumps({"t": created_at.isoformat(), "i": str(row_id)})
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode()).decode())
        UUID(data["i"])
        return datetime.fromisoformat(data["t"]), data["i"]
    except (ValueError, KeyError, TypeError) as exc:
        raise AppError(422, "INVALID_CURSOR", "The pagination cursor is not valid") from exc


def page_of(rows: list[dict[str, Any]], limit: int) -> dict[str, Any]:
    """Given rows fetched with LIMIT limit+1, return the page and the next cursor."""
    items = rows[:limit]
    next_cursor = None
    if len(rows) > limit and items:
        last = items[-1]
        next_cursor = encode_cursor(last["created_at"], last["id"])
    return {"items": items, "next_cursor": next_cursor}

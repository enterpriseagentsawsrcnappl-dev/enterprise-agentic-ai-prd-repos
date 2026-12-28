import csv
import io
import json
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from agentic.core.errors import AppError
from agentic.core.pagination import encode_cursor
from agentic.governance.audit import AuditLog


class FakeDB:
    """In-memory stand-in for agentic.core.db.Database: records writes, serves scripted reads."""

    def __init__(self, rows=None):
        self.executed = []
        self.fetch_calls = []
        self.rows = rows or []

    def execute(self, sql, params=()):
        self.executed.append((sql, tuple(params)))
        return 1

    def fetch_all(self, sql, params=()):
        self.fetch_calls.append((sql, list(params)))
        return list(self.rows)


def _row(created_at, row_id=None, event=None):
    return {
        "id": row_id or uuid4(),
        "actor_id": "user-1",
        "action": "policy.decide",
        "resource_type": "tool",
        "resource_id": "knowledge.search",
        "trace_id": "trace-1",
        "created_at": created_at,
        "event": event if event is not None else {"decision": "allow"},
    }


def test_record_inserts_event_as_json_with_null_safe_defaults():
    db = FakeDB()
    AuditLog(db).record(tenant_id="t1", actor_id=None, action="admin.tenant.create",
                        resource_type="tenant", resource_id=None, trace_id=None)
    sql, params = db.executed[0]
    assert "INSERT INTO audit_events" in sql
    assert params == ("t1", None, "admin.tenant.create", "tenant", None, None, "{}")


def test_record_serialises_non_json_values_with_str_fallback():
    db = FakeDB()
    when = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
    AuditLog(db).record(tenant_id="t1", actor_id="u", action="a", resource_type="r",
                        resource_id="x", trace_id="tr", event={"at": when, "n": 3})
    payload = json.loads(db.executed[0][1][-1])
    assert payload == {"at": str(when), "n": 3}


def test_list_returns_page_without_cursor_when_results_fit():
    rows = [_row(datetime(2026, 1, 3, tzinfo=timezone.utc)), _row(datetime(2026, 1, 2, tzinfo=timezone.utc))]
    db = FakeDB(rows=rows)
    result = AuditLog(db).list("t1", limit=5)
    assert result["items"] == rows
    assert result["next_cursor"] is None
    sql, params = db.fetch_calls[0]
    assert "tenant_id = %s" in sql
    assert params == ["t1", 6]  # fetches limit + 1 to detect a next page


def test_list_emits_cursor_when_more_rows_exist_and_cursor_resumes_after_it():
    base = datetime(2026, 1, 5, tzinfo=timezone.utc)
    rows = [_row(base), _row(base.replace(day=4)), _row(base.replace(day=3))]
    db = FakeDB(rows=rows)
    result = AuditLog(db).list("t1", limit=2)
    assert len(result["items"]) == 2
    assert result["next_cursor"] is not None

    cursor = result["next_cursor"]
    follow = FakeDB(rows=[])
    AuditLog(follow).list("t1", limit=2, cursor=cursor)
    sql, params = follow.fetch_calls[0]
    assert "(created_at, id) < (%s, %s)" in sql
    assert params[1] == rows[1]["created_at"]
    assert params[2] == str(rows[1]["id"])


def test_list_clamps_limit_to_supported_range():
    db = FakeDB()
    AuditLog(db).list("t1", limit=0)
    assert db.fetch_calls[-1][1][-1] == 2  # limit clamped to 1, fetch 1 + 1
    AuditLog(db).list("t1", limit=10_000)
    assert db.fetch_calls[-1][1][-1] == 201  # clamped to 200, fetch 200 + 1


def test_list_rejects_malformed_cursor():
    with pytest.raises(AppError) as exc:
        AuditLog(FakeDB()).list("t1", cursor="not-a-cursor!!")
    assert exc.value.status_code == 422
    assert exc.value.code == "INVALID_CURSOR"


def test_list_accepts_cursor_produced_by_pagination_helper():
    cursor = encode_cursor(datetime(2026, 2, 1, tzinfo=timezone.utc), uuid4())
    db = FakeDB()
    AuditLog(db).list("t1", cursor=cursor)
    assert "(created_at, id) < (%s, %s)" in db.fetch_calls[0][0]


def test_export_csv_writes_header_and_one_row_per_event():
    when = datetime(2026, 3, 4, 5, 6, 7, tzinfo=timezone.utc)
    db = FakeDB(rows=[{
        "created_at": when, "actor_id": "u1", "action": "tool.invoke", "resource_type": "tool",
        "resource_id": "ticket.create", "trace_id": "tr-9", "event": {"risk": "internal_write"},
    }])
    text = AuditLog(db).export_csv("t1", limit=10)
    rows = list(csv.reader(io.StringIO(text)))
    assert rows[0] == ["created_at", "actor_id", "action", "resource_type", "resource_id", "trace_id", "event"]
    assert rows[1] == [when.isoformat(), "u1", "tool.invoke", "tool", "ticket.create", "tr-9",
                       '{"risk": "internal_write"}']
    assert db.fetch_calls[0][1] == ["t1", 10]


def test_export_csv_escapes_commas_and_quotes_in_event_payload():
    when = datetime(2026, 3, 4, tzinfo=timezone.utc)
    db = FakeDB(rows=[{
        "created_at": when, "actor_id": "u", "action": "a", "resource_type": "r",
        "resource_id": None, "trace_id": None, "event": {"note": 'a, "b"'},
    }])
    rows = list(csv.reader(io.StringIO(AuditLog(db).export_csv("t1"))))
    assert json.loads(rows[1][6]) == {"note": 'a, "b"'}


def test_export_csv_with_no_events_returns_only_header():
    text = AuditLog(FakeDB()).export_csv("t1")
    assert text.strip().splitlines() == [
        "created_at,actor_id,action,resource_type,resource_id,trace_id,event"
    ]

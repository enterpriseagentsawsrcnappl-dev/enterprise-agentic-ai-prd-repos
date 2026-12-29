"""Unit tests for agentic/hub/approvals.py: idempotent creation, listing, decisions and expiry."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from agentic.core.errors import AppError
from agentic.core.pagination import encode_cursor
from agentic.hub.approvals import ApprovalService


class FakeDB:
    """Records SQL and answers from scripted queues (fetch_one) or a fixed list (fetch_all)."""

    def __init__(self, one=None, many=None):
        self.one = list(one or [])
        self.many = list(many or [])
        self.statements: list[tuple[str, tuple]] = []
        self.executed: list[tuple[str, tuple]] = []

    def fetch_one(self, sql, params=()):
        self.statements.append((sql, tuple(params)))
        return self.one.pop(0) if self.one else None

    def fetch_all(self, sql, params=()):
        self.statements.append((sql, tuple(params)))
        return self.many

    def execute(self, sql, params=()):
        self.executed.append((sql, tuple(params)))
        return 1


def _row(status="pending", expires_in_minutes=30, **extra):
    now = datetime.now(timezone.utc)
    row = {
        "id": str(uuid4()), "run_id": "run-1", "tool_name": "tickets.create", "risk": "external_write",
        "arguments": {"title": "x"}, "status": status, "requested_by": "user-1", "decided_by": None,
        "decided_at": None, "reason": None, "expires_at": now + timedelta(minutes=expires_in_minutes),
        "created_at": now,
    }
    row.update(extra)
    return row


def _create(service, **overrides):
    kwargs = dict(tenant_id="tenant-1", run_id="run-1", gate_key="gate-a", tool_name="tickets.create",
                  risk="external_write", arguments={"title": "x"}, requested_by="user-1")
    kwargs.update(overrides)
    return service.get_or_create(**kwargs)


def test_get_or_create_inserts_new_approval_with_ttl_and_json_arguments():
    created = _row()
    db = FakeDB(one=[created])
    service = ApprovalService(db, ttl_minutes=45)
    row, is_new = _create(service, arguments={"when": datetime(2026, 1, 1)})
    assert row is created and is_new is True
    sql, params = db.statements[0]
    assert "ON CONFLICT (run_id, gate_key) DO NOTHING" in sql
    assert params[0:3] == ("tenant-1", "run-1", "gate-a")
    # arguments are serialised as JSON, non-JSON values go through default=str.
    assert json.loads(params[5])["when"].startswith("2026-01-01")
    expires = params[7]
    delta = expires - datetime.now(timezone.utc)
    assert timedelta(minutes=44) < delta <= timedelta(minutes=45)
    assert len(db.statements) == 1  # no lookup when the insert succeeded


def test_get_or_create_returns_existing_row_on_conflict_without_new_approval():
    existing = _row(status="approved")
    db = FakeDB(one=[None, existing])  # insert conflicts, lookup finds the original
    row, is_new = _create(ApprovalService(db, ttl_minutes=5))
    assert row is existing and is_new is False
    assert "WHERE run_id = %s AND gate_key = %s" in db.statements[1][0]
    assert db.statements[1][1] == ("run-1", "gate-a")


def test_get_or_create_asserts_when_conflict_row_vanishes():
    db = FakeDB(one=[None, None])
    with pytest.raises(AssertionError):
        _create(ApprovalService(db, ttl_minutes=5))


def test_get_returns_row_and_raises_404_when_missing():
    row = _row()
    service = ApprovalService(FakeDB(one=[row]), ttl_minutes=5)
    assert service.get("tenant-1", row["id"]) is row
    with pytest.raises(AppError) as exc:
        ApprovalService(FakeDB(one=[None]), ttl_minutes=5).get("tenant-1", "missing")
    assert exc.value.status_code == 404 and exc.value.code == "NOT_FOUND"


def test_list_filters_by_status_applies_limit_and_builds_next_cursor():
    now = datetime.now(timezone.utc)
    rows = [_row(created_at=now - timedelta(minutes=i)) for i in range(3)]  # limit+1 rows returned
    db = FakeDB(many=rows)
    result = ApprovalService(db, ttl_minutes=5).list("tenant-1", "pending", limit=2, cursor=None)
    sql, params = db.statements[0]
    assert "AND status = %s" in sql
    assert params == ("tenant-1", "pending", 3)  # limit + 1 probe row
    assert result["items"] == rows[:2]
    assert result["next_cursor"] is not None


def test_list_without_more_rows_has_no_cursor_and_clamps_limit():
    rows = [_row()]
    db = FakeDB(many=rows)
    result = ApprovalService(db, ttl_minutes=5).list("tenant-1", None, limit=0, cursor=None)
    assert result == {"items": rows, "next_cursor": None}
    assert db.statements[0][1] == ("tenant-1", 2)  # limit clamped to 1, probe adds one
    assert "status" not in db.statements[0][0].split("WHERE")[1].split("ORDER")[0]


def test_list_applies_keyset_cursor_and_caps_limit_at_100():
    created = datetime(2026, 3, 1, tzinfo=timezone.utc)
    cursor_id = str(uuid4())
    db = FakeDB(many=[])
    ApprovalService(db, ttl_minutes=5).list("tenant-1", None, limit=500, cursor=encode_cursor(created, cursor_id))
    sql, params = db.statements[0]
    assert "(created_at, id) < (%s, %s)" in sql
    assert params[-1] == 101
    assert params[1] == created and params[2] == cursor_id


def test_decide_rejects_unknown_decision_before_touching_db():
    db = FakeDB()
    with pytest.raises(AppError) as exc:
        ApprovalService(db, 5).decide(tenant_id="t", approval_id="a", decided_by="u", decision="maybe", reason=None)
    assert exc.value.status_code == 422
    assert db.statements == [] and db.executed == []


@pytest.mark.parametrize("decision,expected", [("approve", "approved"), ("reject", "rejected")])
def test_decide_pending_approval_transitions_status(decision, expected):
    pending = _row()
    decided = dict(pending, status=expected, decided_by="reviewer-1", reason="ok")
    db = FakeDB(one=[pending, decided])
    result = ApprovalService(db, 5).decide(tenant_id="t", approval_id=pending["id"], decided_by="reviewer-1",
                                           decision=decision, reason="ok")
    assert result is decided
    update_sql, update_params = db.statements[1]
    assert "WHERE id = %s AND status = 'pending'" in update_sql
    assert update_params == (expected, "reviewer-1", "ok", pending["id"])


def test_decide_on_already_decided_approval_conflicts():
    db = FakeDB(one=[_row(status="approved")])
    with pytest.raises(AppError) as exc:
        ApprovalService(db, 5).decide(tenant_id="t", approval_id="a", decided_by="u", decision="reject", reason=None)
    assert exc.value.status_code == 409 and exc.value.code == "CONFLICT"
    assert "already approved" in exc.value.message
    assert db.executed == []


def test_decide_after_expiry_marks_expired_and_refuses():
    expired = _row(expires_in_minutes=-1)
    db = FakeDB(one=[expired])
    with pytest.raises(AppError) as exc:
        ApprovalService(db, 5).decide(tenant_id="t", approval_id=expired["id"], decided_by="u",
                                      decision="approve", reason=None)
    assert exc.value.code == "APPROVAL_EXPIRED" and exc.value.status_code == 409
    assert db.executed[0][0].strip().startswith("UPDATE approvals SET status = 'expired'")
    assert db.executed[0][1] == (expired["id"],)
    # Only the lookup ran: no approve/reject update.
    assert len(db.statements) == 1


def test_decide_lost_race_reports_concurrent_decision():
    pending = _row()
    db = FakeDB(one=[pending, None])  # the conditional UPDATE matched no pending row
    with pytest.raises(AppError) as exc:
        ApprovalService(db, 5).decide(tenant_id="t", approval_id=pending["id"], decided_by="u",
                                      decision="approve", reason=None)
    assert exc.value.code == "CONFLICT" and "concurrently" in exc.value.message

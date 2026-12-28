import json
from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest

from agentic.agent_sdk.events import TERMINAL, TERMINAL_STATUSES, EventStore


class FakeDB:
    def __init__(self, rows=None):
        self.rows = rows or []
        self.executed = []
        self.queried = []

    def execute(self, sql, params=()):
        self.executed.append((sql, tuple(params)))
        return 1

    def fetch_all(self, sql, params=()):
        self.queried.append((sql, tuple(params)))
        return list(self.rows)


def test_terminal_sets_match_run_states():
    assert TERMINAL == {"run.succeeded", "run.failed", "run.cancelled"}
    assert TERMINAL_STATUSES == {"succeeded", "failed", "cancelled"}


def test_emit_inserts_scoped_row_with_json_payload():
    db = FakeDB()
    store = EventStore(db)
    store.emit(tenant_id="t1", run_id="r1", trace_id="tr", event_type="run.step", data={"n": 1})

    sql, params = db.executed[0]
    assert "INSERT INTO run_events" in sql
    assert params == ("t1", "r1", "run.step", "tr", json.dumps({"n": 1}))


def test_emit_serialises_non_json_values_with_str_fallback():
    db = FakeDB()
    when = datetime(2026, 1, 2, tzinfo=timezone.utc)
    EventStore(db).emit(tenant_id="t", run_id="r", trace_id="x", event_type="e", data={"at": when})
    assert json.loads(db.executed[0][1][4]) == {"at": str(when)}


def _row(seq=1, run_id_tenant="t1"):
    return {
        "seq": seq,
        "event_id": uuid4(),
        "event_type": "run.step",
        "schema_version": 1,
        "occurred_at": datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc),
        "tenant_id": UUID("11111111-1111-1111-1111-111111111111"),
        "trace_id": "trace-1",
        "data": {"ok": True},
    }


def test_list_maps_rows_to_event_envelopes():
    db = FakeDB(rows=[_row(seq=5)])
    events = EventStore(db).list(tenant_id="t1", run_id="run-9", after=4)

    assert len(events) == 1
    ev = events[0]
    assert ev["seq"] == 5
    assert ev["event_type"] == "run.step"
    assert ev["schema_version"] == 1
    assert ev["occurred_at"] == "2026-05-01T12:00:00+00:00"
    assert ev["tenant_id"] == "11111111-1111-1111-1111-111111111111"
    assert ev["trace_id"] == "trace-1"
    assert ev["subject"] == "agent-run/run-9"
    assert ev["data"] == {"ok": True}
    assert isinstance(ev["event_id"], str)


def test_list_filters_by_tenant_run_and_cursor():
    db = FakeDB()
    EventStore(db).list(tenant_id="t1", run_id="r1", after=10, limit=50)
    sql, params = db.queried[0]
    assert "tenant_id = %s AND run_id = %s AND seq > %s" in sql
    assert params == ("t1", "r1", 10, 50)


@pytest.mark.parametrize(
    "requested, expected",
    [(0, 1), (-5, 1), (1000, 500), (200, 200)],
)
def test_list_clamps_limit_between_1_and_500(requested, expected):
    db = FakeDB()
    EventStore(db).list(tenant_id="t", run_id="r", limit=requested)
    assert db.queried[0][1][-1] == expected


def test_list_defaults_to_start_of_stream():
    db = FakeDB()
    EventStore(db).list(tenant_id="t", run_id="r")
    assert db.queried[0][1] == ("t", "r", 0, 200)


def test_list_returns_empty_when_no_rows():
    assert EventStore(FakeDB()).list(tenant_id="t", run_id="r") == []

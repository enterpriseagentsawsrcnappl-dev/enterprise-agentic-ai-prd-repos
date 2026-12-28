"""Unit tests for agentic.observability.metrics using an in-memory fake database."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

import pytest

from agentic.core.errors import AppError
from agentic.observability import metrics

ORIGIN = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)


class FakeDB:
    """Routes SQL to canned rows by a unique substring of the statement."""

    def __init__(self, one: dict[str, Any] | None = None, many: dict[str, Any] | None = None) -> None:
        self.one = one or {}
        self.many = many or {}
        self.calls: list[tuple[str, str, Any]] = []

    @staticmethod
    def _pick(table: dict[str, Any], sql: str) -> Any:
        for key, value in table.items():
            if key in sql:
                return value
        raise AssertionError(f"unexpected SQL: {sql}")

    def fetch_one(self, sql: str, params: Any = None) -> Any:
        self.calls.append(("one", sql, params))
        return self._pick(self.one, sql)

    def fetch_all(self, sql: str, params: Any = None) -> Any:
        self.calls.append(("all", sql, params))
        return self._pick(self.many, sql)

    def execute(self, sql: str, params: Any = None) -> None:
        self.calls.append(("exec", sql, params))


def _summary_db(**overrides: Any) -> FakeDB:
    agent_id = uuid4()
    one = {
        "count(*) AS runs_total": {"runs_total": 4, "p50": 120.0, "p95": 480.5, "prompt_tokens": 100,
                                   "completion_tokens": 50, "cost": 0.0123456789},
        "FROM tool_invocations": {"n": 7},
        "FROM policy_decisions": {"n": 2},
        "FROM approvals": {"n": 1},
    }
    many = {
        "SELECT status, count(*)": [{"status": "succeeded", "n": 2}, {"status": "failed", "n": 1},
                                    {"status": "running", "n": 1}],
        "FROM agents a": [
            {"agent_id": agent_id, "agent_name": "research", "runs": 3, "latency_ms_p95": 300.0,
             "estimated_cost_usd": 0.01},
            {"agent_id": uuid4(), "agent_name": "idle", "runs": 0, "latency_ms_p95": None,
             "estimated_cost_usd": 0},
        ],
        "FROM run_events": [{"model": "gpt-x", "calls": 3, "tokens": 900, "estimated_cost_usd": 0.02}],
        "date_trunc('hour'": [{"hour": datetime(2026, 1, 1, 10), "runs": 3, "failures": 1}],
    }
    one.update(overrides.get("one", {}))
    many.update(overrides.get("many", {}))
    return FakeDB(one, many)


# ---------- summary ----------

def test_summary_builds_full_kpi_payload() -> None:
    db = _summary_db()
    out = metrics.summary(db, "tenant-a", "24h")

    assert out["window"] == "24h"
    assert out["runs_total"] == 4
    assert out["runs_by_status"] == {"succeeded": 2, "failed": 1, "running": 1}
    # finished = succeeded + failed + cancelled = 3, succeeded = 2
    assert out["success_rate"] == pytest.approx(0.6667)
    assert out["latency_ms_p50"] == 120.0
    assert out["latency_ms_p95"] == 480.5
    assert out["prompt_tokens"] == 100
    assert out["completion_tokens"] == 50
    assert out["estimated_cost_usd"] == 0.012346
    assert out["tool_calls"] == 7
    assert out["policy_denials"] == 2
    assert out["pending_approvals"] == 1
    assert out["by_agent"][0]["agent_name"] == "research"
    assert out["by_agent"][0]["latency_ms_p95"] == 300.0
    assert out["by_agent"][1]["latency_ms_p95"] is None
    assert out["by_agent"][1]["estimated_cost_usd"] == 0.0
    assert out["by_model"] == [{"model": "gpt-x", "calls": 3, "tokens": 900, "estimated_cost_usd": 0.02}]
    assert out["timeseries"] == [{"hour": "2026-01-01T10:00:00", "runs": 3, "failures": 1}]


def test_summary_passes_tenant_and_interval_params() -> None:
    db = _summary_db()
    metrics.summary(db, "tenant-a", "1h")
    scoped = [params for kind, sql, params in db.calls if "agent_runs" in sql and kind == "all"]
    assert scoped and all(p == {"t": "tenant-a", "w": "1 hour"} for p in scoped)
    pending_call = [params for _, sql, params in db.calls if "FROM approvals" in sql]
    assert pending_call == [("tenant-a",)]


@pytest.mark.parametrize(("window", "interval"), [("1h", "1 hour"), ("7d", "7 days"),
                                                  ("24h", "24 hours"), ("bogus", "24 hours")])
def test_summary_window_mapping(window: str, interval: str) -> None:
    db = _summary_db()
    out = metrics.summary(db, "t", window)
    assert out["window"] == window
    assert {"t": "t", "w": interval} in [p for _, _, p in db.calls if isinstance(p, dict)]


def test_summary_without_finished_runs_has_no_success_rate_and_null_percentiles() -> None:
    db = _summary_db(
        # SQL wraps the token and cost sums in coalesce(..., 0), so they are never NULL.
        one={"count(*) AS runs_total": {"runs_total": 2, "p50": None, "p95": None, "prompt_tokens": 0,
                                        "completion_tokens": 0, "cost": 0}},
        many={"SELECT status, count(*)": [{"status": "running", "n": 2}]},
    )
    out = metrics.summary(db, "t", "1h")
    assert out["success_rate"] is None
    assert out["latency_ms_p50"] is None
    assert out["latency_ms_p95"] is None
    assert out["prompt_tokens"] == 0
    assert out["estimated_cost_usd"] == 0.0


def test_summary_cancelled_runs_count_as_finished_but_not_successful() -> None:
    db = _summary_db(many={"SELECT status, count(*)": [{"status": "cancelled", "n": 3}]})
    out = metrics.summary(db, "t", "7d")
    assert out["success_rate"] == 0.0


def test_summary_empty_agent_and_model_lists() -> None:
    db = _summary_db(many={"FROM agents a": [], "FROM run_events": [], "date_trunc('hour'": []})
    out = metrics.summary(db, "t", "24h")
    assert out["by_agent"] == []
    assert out["by_model"] == []
    assert out["timeseries"] == []


# ---------- trace ----------

def _ev(seq: int, event_type: str, offset_ms: float, data: Any = None) -> dict[str, Any]:
    return {"seq": seq, "event_type": event_type,
            "occurred_at": ORIGIN + timedelta(milliseconds=offset_ms), "data": data}


def _trace_db(events: list[dict[str, Any]] | None, trace_id: str | None = "trace-1") -> FakeDB:
    run_row = None if trace_id is None and events is None else {"trace_id": trace_id}
    return FakeDB(one={"SELECT trace_id FROM agent_runs": run_row},
                  many={"FROM run_events": events or []})


def test_trace_missing_run_raises_not_found() -> None:
    db = FakeDB(one={"SELECT trace_id FROM agent_runs": None}, many={"FROM run_events": []})
    with pytest.raises(AppError) as exc:
        metrics.trace(db, "t", "run-x")
    assert exc.value.status_code == 404
    assert exc.value.code == "NOT_FOUND"


def test_trace_without_events_returns_empty_spans() -> None:
    out = metrics.trace(_trace_db([]), "t", "run-1")
    assert out == {"run_id": "run-1", "trace_id": "trace-1", "spans": []}


def test_trace_derives_spans_from_a_full_run() -> None:
    events = [
        _ev(1, "run.started", 0, {}),
        _ev(2, "agent.step", 10, {"step": 1}),
        _ev(3, "memory.recalled", 20, {}),
        _ev(4, "knowledge.retrieved", 30, {}),
        _ev(5, "tool.call.requested", 40, {"tool": "search", "risk": "low"}),
        _ev(6, "policy.decision", 45, {"decision": "allow"}),
        _ev(7, "tool.call.completed", 100, {"tool": "search", "status": "succeeded", "duration_ms": 30.0}),
        _ev(8, "model.call.completed", 200, {"model": "m1", "latency_ms": 120.0, "prompt_tokens": 1,
                                             "output": "secret"}),
        _ev(9, "policy.decision", 210, {"decision": "deny"}),
        _ev(10, "approval.requested", 220, {}),
        _ev(11, "run.failed", 300, {}),
    ]
    out = metrics.trace(_trace_db(events), "t", "run-1")
    spans = out["spans"]
    assert out["trace_id"] == "trace-1"
    assert [s["name"] for s in spans] == [
        "run.started", "step:1", "memory.recalled", "knowledge.retrieved", "policy.decision",
        "tool:search", "model:m1", "policy.decision", "approval.requested", "run.failed",
    ]
    by_name_kind = [(s["name"], s["kind"]) for s in spans]
    assert ("memory.recalled", "memory") in by_name_kind
    assert ("knowledge.retrieved", "knowledge") in by_name_kind
    assert ("approval.requested", "approval") in by_name_kind

    tool = spans[5]
    # begins at the request (40ms); duration is max(completed - begin, reported duration) = 60ms
    assert tool["start_ms"] == 40.0
    assert tool["duration_ms"] == 60.0
    assert tool["status"] == "ok"
    assert tool["attributes"] == {"tool_status": "succeeded"}

    model = spans[6]
    assert model["start_ms"] == 200.0
    assert model["duration_ms"] == 120.0
    assert "output" not in model["attributes"]
    assert model["attributes"]["model"] == "m1"

    assert spans[7]["status"] == "denied"
    assert spans[7]["attributes"] == {"decision": "deny"}
    assert spans[9]["status"] == "error"
    assert spans[9]["kind"] == "run"
    assert spans[1]["attributes"] == {"step": 1}


@pytest.mark.parametrize(("tool_status", "expected"), [
    ("succeeded", "ok"),
    ("denied", "denied"),
    ("approval_required", "denied"),
    ("timeout", "error"),
    (None, "error"),
])
def test_trace_maps_tool_completion_status(tool_status: Any, expected: str) -> None:
    events = [
        _ev(1, "tool.call.requested", 0, {"tool": "t", "risk": "high"}),
        _ev(2, "tool.call.completed", 5, {"tool": "t", "status": tool_status}),
    ]
    span = metrics.trace(_trace_db(events), "t", "run-1")["spans"][0]
    assert span["status"] == expected
    assert span["attributes"] == {"tool_status": tool_status}


def test_trace_tool_completed_without_request_uses_completion_as_start() -> None:
    events = [_ev(1, "tool.call.completed", 50, {"tool": "orphan", "status": "succeeded", "duration_ms": 75.0})]
    span = metrics.trace(_trace_db(events), "t", "run-1")["spans"][0]
    assert span["name"] == "tool:orphan"
    assert span["start_ms"] == 0.0
    assert span["duration_ms"] == 75.0


def test_trace_tool_request_without_completion_emits_no_span() -> None:
    events = [_ev(1, "tool.call.requested", 0, {"tool": "pending"}), _ev(2, "run.started", 5, None)]
    spans = metrics.trace(_trace_db(events), "t", "run-1")["spans"]
    assert [s["name"] for s in spans] == ["run.started"]
    assert spans[0]["attributes"] == {}


def test_trace_fallback_names_and_durations() -> None:
    events = [
        _ev(1, "agent.step", 0, {}),                      # no step number
        _ev(2, "model.call.completed", 5, {}),            # no model, no latency
        _ev(3, "tool.call.completed", 9, {}),             # no tool name, no duration, no request
        _ev(4, "custom.event", 12, None),                 # unknown type, null payload
    ]
    spans = metrics.trace(_trace_db(events), "t", "run-1")["spans"]
    assert spans[0]["name"] == "step:?"
    assert spans[1]["name"] == "model:?"
    assert spans[1]["duration_ms"] == 0.0
    assert spans[2]["name"] == "tool:None"
    assert spans[2]["status"] == "error"
    assert spans[3]["name"] == "custom.event"
    assert spans[3]["kind"] == "run"
    assert spans[3]["status"] == "ok"
    assert spans[3]["attributes"] == {}


def test_trace_run_failed_is_error_status_and_policy_allow_is_ok() -> None:
    events = [_ev(1, "policy.decision", 0, {"decision": "allow"}), _ev(2, "run.failed", 1, {"reason": "x"})]
    spans = metrics.trace(_trace_db(events), "t", "run-1")["spans"]
    assert spans[0]["status"] == "ok"
    assert spans[1]["status"] == "error"
    assert spans[1]["attributes"] == {"reason": "x"}

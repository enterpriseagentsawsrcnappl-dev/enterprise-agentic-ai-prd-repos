"""Operational views (PRD-013, PRD-017): run KPIs, cost by agent and model, and run traces.

All queries are tenant-scoped. Data comes from the system of record (agent_runs, run_events,
tool_invocations, policy_decisions, approvals), so the dashboard reconciles with the audit trail.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from agentic.core.db import Database

_WINDOWS = {"1h": "1 hour", "24h": "24 hours", "7d": "7 days"}


def summary(db: Database, tenant_id: str, window: str) -> dict[str, Any]:
    interval = _WINDOWS.get(window, "24 hours")
    params = {"t": tenant_id, "w": interval}
    by_status = db.fetch_all(
        """SELECT status, count(*) AS n FROM agent_runs
           WHERE tenant_id = %(t)s AND created_at > now() - %(w)s::interval GROUP BY status""", params)
    totals = db.fetch_one(
        """
        SELECT count(*) AS runs_total,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY (usage->>'latency_ms')::float) AS p50,
               percentile_cont(0.95) WITHIN GROUP (ORDER BY (usage->>'latency_ms')::float) AS p95,
               coalesce(sum((usage->>'prompt_tokens')::int), 0) AS prompt_tokens,
               coalesce(sum((usage->>'completion_tokens')::int), 0) AS completion_tokens,
               coalesce(sum((usage->>'estimated_cost_usd')::float), 0) AS cost
        FROM agent_runs WHERE tenant_id = %(t)s AND created_at > now() - %(w)s::interval
        """, params)
    tool_calls = db.fetch_one(
        """SELECT count(*) AS n FROM tool_invocations
           WHERE tenant_id = %(t)s AND started_at > now() - %(w)s::interval""", params)
    denials = db.fetch_one(
        """SELECT count(*) AS n FROM policy_decisions
           WHERE tenant_id = %(t)s AND decision = 'deny' AND created_at > now() - %(w)s::interval""", params)
    pending = db.fetch_one("SELECT count(*) AS n FROM approvals WHERE tenant_id = %s AND status = 'pending'",
                           (tenant_id,))
    by_agent = db.fetch_all(
        """
        SELECT a.id AS agent_id, a.name AS agent_name, count(r.id) AS runs,
               percentile_cont(0.95) WITHIN GROUP (ORDER BY (r.usage->>'latency_ms')::float) AS latency_ms_p95,
               coalesce(sum((r.usage->>'estimated_cost_usd')::float), 0) AS estimated_cost_usd
        FROM agents a LEFT JOIN agent_runs r ON r.agent_id = a.id AND r.created_at > now() - %(w)s::interval
        WHERE a.tenant_id = %(t)s GROUP BY a.id, a.name ORDER BY runs DESC, a.name
        """, params)
    by_model = db.fetch_all(
        """
        SELECT data->>'model' AS model, count(*) AS calls,
               coalesce(sum((data->>'prompt_tokens')::int + (data->>'completion_tokens')::int), 0) AS tokens,
               coalesce(sum((data->>'estimated_cost_usd')::float), 0) AS estimated_cost_usd
        FROM run_events
        WHERE tenant_id = %(t)s AND event_type = 'model.call.completed' AND occurred_at > now() - %(w)s::interval
        GROUP BY data->>'model' ORDER BY calls DESC
        """, params)
    series = db.fetch_all(
        """
        SELECT date_trunc('hour', created_at) AS hour, count(*) AS runs,
               count(*) FILTER (WHERE status = 'failed') AS failures
        FROM agent_runs WHERE tenant_id = %(t)s AND created_at > now() - %(w)s::interval
        GROUP BY 1 ORDER BY 1
        """, params)
    finished = sum(int(r["n"]) for r in by_status if r["status"] in ("succeeded", "failed", "cancelled"))
    succeeded = sum(int(r["n"]) for r in by_status if r["status"] == "succeeded")
    return {
        "window": window,
        "runs_total": int(totals["runs_total"]),
        "runs_by_status": {r["status"]: int(r["n"]) for r in by_status},
        "success_rate": round(succeeded / finished, 4) if finished else None,
        "latency_ms_p50": round(totals["p50"], 2) if totals["p50"] is not None else None,
        "latency_ms_p95": round(totals["p95"], 2) if totals["p95"] is not None else None,
        "prompt_tokens": int(totals["prompt_tokens"]),
        "completion_tokens": int(totals["completion_tokens"]),
        "estimated_cost_usd": round(float(totals["cost"]), 6),
        "tool_calls": int(tool_calls["n"]),
        "policy_denials": int(denials["n"]),
        "pending_approvals": int(pending["n"]),
        "by_agent": [
            {"agent_id": str(r["agent_id"]), "agent_name": r["agent_name"], "runs": int(r["runs"]),
             "latency_ms_p95": round(r["latency_ms_p95"], 2) if r["latency_ms_p95"] is not None else None,
             "estimated_cost_usd": round(float(r["estimated_cost_usd"]), 6)}
            for r in by_agent
        ],
        "by_model": [
            {"model": r["model"], "calls": int(r["calls"]), "tokens": int(r["tokens"]),
             "estimated_cost_usd": round(float(r["estimated_cost_usd"]), 6)}
            for r in by_model
        ],
        "timeseries": [
            {"hour": r["hour"].isoformat(), "runs": int(r["runs"]), "failures": int(r["failures"])}
            for r in series
        ],
    }


_KIND_BY_EVENT = {
    "run.started": "run", "agent.step": "run", "memory.recalled": "memory", "memory.write": "memory",
    "knowledge.retrieved": "knowledge", "model.call.completed": "model", "policy.decision": "policy",
    "tool.call.requested": "tool", "tool.call.completed": "tool", "approval.requested": "approval",
    "approval.decided": "approval", "run.waiting_approval": "approval",
    "run.succeeded": "run", "run.failed": "run", "run.cancelled": "run",
}


def trace(db: Database, tenant_id: str, run_id: str) -> dict[str, Any]:
    """Waterfall spans derived from the run's event envelope (start offsets relative to the first event)."""
    run = db.fetch_one("SELECT trace_id FROM agent_runs WHERE tenant_id = %s AND id = %s", (tenant_id, run_id))
    if run is None:
        from agentic.core.errors import AppError

        raise AppError(404, "NOT_FOUND", "Run not found")
    events = db.fetch_all(
        "SELECT seq, event_type, occurred_at, data FROM run_events WHERE tenant_id = %s AND run_id = %s ORDER BY seq",
        (tenant_id, run_id))
    if not events:
        return {"run_id": run_id, "trace_id": run["trace_id"], "spans": []}
    origin: datetime = events[0]["occurred_at"]
    spans: list[dict[str, Any]] = []
    open_tools: dict[str, dict[str, Any]] = {}
    for ev in events:
        offset = (ev["occurred_at"] - origin).total_seconds() * 1000
        kind = _KIND_BY_EVENT.get(ev["event_type"], "run")
        data = ev["data"] or {}
        if ev["event_type"] == "tool.call.requested":
            open_tools[data.get("tool", "")] = {"name": f"tool:{data.get('tool')}", "kind": "tool", "start_ms": offset,
                                                "attributes": {"risk": data.get("risk")}}
            continue
        if ev["event_type"] == "tool.call.completed":
            start = open_tools.pop(data.get("tool", ""), None)
            begin = start["start_ms"] if start else offset
            status = {"succeeded": "ok", "denied": "denied", "approval_required": "denied"}.get(data.get("status"), "error")
            spans.append({"name": f"tool:{data.get('tool')}", "kind": "tool", "start_ms": round(begin, 2),
                          "duration_ms": round(max(offset - begin, data.get("duration_ms", 0.0)), 2),
                          "status": status, "attributes": {"tool_status": data.get("status")}})
            continue
        duration = float(data.get("latency_ms", 0.0)) if ev["event_type"] == "model.call.completed" else 0.0
        name = ev["event_type"] if ev["event_type"] != "agent.step" else f"step:{data.get('step', '?')}"
        if ev["event_type"] == "model.call.completed":
            name = f"model:{data.get('model', '?')}"
        status = "error" if ev["event_type"] in ("run.failed",) else "denied" if (
            ev["event_type"] == "policy.decision" and data.get("decision") == "deny") else "ok"
        spans.append({"name": name, "kind": kind, "start_ms": round(offset, 2), "duration_ms": round(duration, 2),
                      "status": status, "attributes": {k: v for k, v in data.items() if k not in ("output",)}})
    return {"run_id": run_id, "trace_id": run["trace_id"], "spans": spans}

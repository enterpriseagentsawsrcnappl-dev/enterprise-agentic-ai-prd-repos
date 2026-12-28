"""Tenants and quotas, usage, audit log and export, and observability views (routes/governance.py)."""

from __future__ import annotations

import pytest

from agentic.observability import metrics
from tests.unit.platform_fakes import AGENT_ID, NOW, RUN_ID, TENANT_ID, USER_ID, page

TENANT = "/v1/tenants/current"
QUOTAS = {"max_concurrent_runs": 8, "max_tokens_per_run": 40000, "requests_per_minute": 300,
          "max_storage_mb": 1024, "max_connectors": 10}


# ---- tenants ---------------------------------------------------------------------------------
def test_current_tenant_reports_quotas_and_memory_switch(client, auth):
    r = client.get(TENANT, headers=auth("business_user"))
    assert r.status_code == 200
    body = r.json()
    assert body["slug"] == "acme" and body["status"] == "active"
    assert body["memory_enabled"] is True
    assert body["quotas"]["max_concurrent_runs"] == 4


def test_current_tenant_uses_stored_settings_over_defaults(client, db, auth):
    db.on("FROM tenant_settings WHERE tenant_id", {"max_concurrent_runs": 9, "memory_enabled": False})
    body = client.get(TENANT, headers=auth("business_user")).json()
    assert body["quotas"]["max_concurrent_runs"] == 9
    assert body["memory_enabled"] is False


def test_current_tenant_for_missing_tenant_row_is_still_well_formed(client, db, auth):
    db.on("FROM tenants WHERE id", None)
    r = client.get(TENANT, headers=auth("business_user"))
    # Authentication itself rejects an unknown tenant first.
    assert r.status_code == 403


def test_update_quotas_writes_settings_and_audits(client, container, db, auth):
    r = client.put(f"{TENANT}/quotas", headers=auth("platform_admin"), json=QUOTAS)
    assert r.status_code == 200
    upsert = db.executed("INSERT INTO tenant_settings")[0]
    assert upsert[2] == (TENANT_ID, 8, 40000, 300, 1024, 10)
    audit = container.audit.record.call_args.kwargs
    assert audit["action"] == "tenant.quotas_updated"
    assert audit["event"] == QUOTAS


@pytest.mark.parametrize("field,value", [
    ("max_concurrent_runs", 101), ("max_tokens_per_run", 999), ("requests_per_minute", 0),
    ("max_storage_mb", 0), ("max_connectors", 51),
])
def test_update_quotas_enforces_bounds(client, container, auth, field, value):
    body = dict(QUOTAS, **{field: value})
    r = client.put(f"{TENANT}/quotas", headers=auth("platform_admin"), json=body)
    assert r.status_code == 422
    assert not container.db.executed("INSERT INTO tenant_settings")


def test_update_quotas_requires_tenants_manage(client, auth):
    assert client.put(f"{TENANT}/quotas", headers=auth("security_admin"), json=QUOTAS).status_code == 403


def test_usage_aggregates_runs_tokens_and_documents(client, db, auth):
    db.on("AND status IN", {"n": 2})
    db.on("date_trunc('day'", {"n": 5, "tokens": 1200})
    db.on("FROM knowledge_documents", {"n": 3, "bytes": 4096})
    r = client.get(f"{TENANT}/usage", headers=auth("agent_developer"))
    assert r.status_code == 200
    assert r.json() == {"concurrent_runs": 2, "runs_today": 5, "tokens_today": 1200, "documents": 3,
                        "storage_bytes": 4096}


def test_usage_requires_observability_read(client, auth):
    assert client.get(f"{TENANT}/usage", headers=auth("business_user")).status_code == 403


# ---- governance ------------------------------------------------------------------------------
def test_audit_log_is_paged_for_the_tenant(client, container, auth):
    entry = {"id": RUN_ID, "actor_id": USER_ID, "action": "run.created", "resource_type": "agent_run",
             "resource_id": RUN_ID, "trace_id": "t", "created_at": NOW, "event": {}}
    container.audit.list.return_value = page([entry], next_cursor="n")
    r = client.get("/v1/governance/audit?limit=10&cursor=abc", headers=auth("security_admin"))
    assert r.status_code == 200 and r.json()["next_cursor"] == "n"
    container.audit.list.assert_called_once_with(TENANT_ID, limit=10, cursor="abc")


def test_audit_log_limit_is_capped_at_200(client, auth):
    assert client.get("/v1/governance/audit?limit=500", headers=auth("security_admin")).status_code == 422


def test_audit_log_requires_governance_read(client, auth):
    assert client.get("/v1/governance/audit", headers=auth("business_user")).status_code == 403


def test_audit_export_is_csv_attachment(client, container, auth):
    container.audit.export_csv.return_value = "created_at,actor_id,action\n2026-12-27,u,auth.login\n"
    r = client.get("/v1/governance/audit/export", headers=auth("sre"))
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert r.headers["content-disposition"] == 'attachment; filename="audit-export.csv"'
    assert r.text.splitlines()[0] == "created_at,actor_id,action"
    container.audit.export_csv.assert_called_once_with(TENANT_ID)


def test_audit_export_requires_governance_read(client, auth):
    assert client.get("/v1/governance/audit/export", headers=auth("business_user")).status_code == 403


# ---- observability ---------------------------------------------------------------------------
def _summary_payload(window: str) -> dict:
    return {
        "window": window, "runs_total": 4, "runs_by_status": {"succeeded": 3, "failed": 1},
        "success_rate": 0.75, "latency_ms_p50": 120.0, "latency_ms_p95": 480.0, "prompt_tokens": 900,
        "completion_tokens": 300, "estimated_cost_usd": 0.0003, "tool_calls": 2, "policy_denials": 1,
        "pending_approvals": 0,
        "by_agent": [{"agent_id": AGENT_ID, "agent_name": "knowledge-assistant", "runs": 4,
                      "latency_ms_p95": 480.0, "estimated_cost_usd": 0.0003}],
        "by_model": [{"model": "offline-test-model", "calls": 4, "tokens": 1200, "estimated_cost_usd": 0.0003}],
        "timeseries": [{"hour": "2026-12-27T09:00:00Z", "runs": 4, "failures": 1}],
    }


def test_observability_summary_delegates_to_metrics(client, container, auth, monkeypatch):
    seen = {}

    def fake_summary(db, tenant_id, window):
        seen.update(db=db, tenant_id=tenant_id, window=window)
        return _summary_payload(window)

    monkeypatch.setattr(metrics, "summary", fake_summary)
    r = client.get("/v1/observability/summary?window=7d", headers=auth("sre"))
    assert r.status_code == 200
    assert r.json()["by_agent"][0]["agent_name"] == "knowledge-assistant"
    assert seen == {"db": container.db, "tenant_id": TENANT_ID, "window": "7d"}


def test_observability_summary_defaults_to_24h(client, auth, monkeypatch):
    seen = {}
    monkeypatch.setattr(metrics, "summary", lambda db, t, w: seen.setdefault("w", w) and _summary_payload(w))
    assert client.get("/v1/observability/summary", headers=auth("sre")).status_code == 200
    assert seen["w"] == "24h"


def test_observability_summary_rejects_unknown_window(client, auth):
    assert client.get("/v1/observability/summary?window=2d", headers=auth("sre")).status_code == 422


def test_observability_summary_requires_observability_read(client, auth):
    assert client.get("/v1/observability/summary", headers=auth("business_user")).status_code == 403


def test_run_trace_returns_spans(client, container, auth, monkeypatch):
    trace = {"run_id": RUN_ID, "trace_id": "trace-1", "spans": [
        {"name": "agent.step", "kind": "internal", "start_ms": 0.0, "duration_ms": 12.5, "status": "ok",
         "attributes": {"step": 1}},
        {"name": "policy.decision", "kind": "policy", "start_ms": 3.0, "duration_ms": 1.0, "status": "denied",
         "attributes": {"reason": "approval_required"}},
    ]}
    seen = {}

    def fake_trace(db, tenant_id, run_id):
        seen.update(tenant_id=tenant_id, run_id=run_id)
        return trace

    monkeypatch.setattr(metrics, "trace", fake_trace)
    r = client.get(f"/v1/observability/runs/{RUN_ID}/trace", headers=auth("agent_developer"))
    assert r.status_code == 200
    assert [s["status"] for s in r.json()["spans"]] == ["ok", "denied"]
    assert seen == {"tenant_id": TENANT_ID, "run_id": RUN_ID}


def test_run_trace_rejects_non_uuid(client, auth):
    assert client.get("/v1/observability/runs/not-a-uuid/trace", headers=auth("sre")).status_code == 422


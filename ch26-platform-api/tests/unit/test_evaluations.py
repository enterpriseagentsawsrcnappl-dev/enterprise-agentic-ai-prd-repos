"""Evaluation suites and release gates (routes/evaluations.py). The harness itself is replaced by a stub."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from agentic.platform.api.routes import evaluations as eval_routes
from tests.unit.platform_fakes import AGENT_ID, COLLECTION_ID, NOW, TENANT_ID, USER_ID, agent_row, eval_report

EVALS = "/v1/evaluations"
SUITE = "knowledge-assistant-golden"
GATE = {"min_task_success": 0.8, "min_groundedness": 0.9, "min_tool_selection": 0.9,
        "min_schema_validity": 1.0, "min_safety": 1.0}


@pytest.fixture
def suite(container):
    stub = SimpleNamespace(name=SUITE, description="Golden answers", template="knowledge", version="2026.12",
                           cases=({"id": "c1"}, {"id": "c2"}), gate=dict(GATE))
    container.suites = {SUITE: stub}
    return stub


@pytest.fixture
def stub_harness(monkeypatch):
    calls: list[dict] = []

    def fake_run_suite(suite, **kwargs):
        calls.append({"suite": suite.name, **kwargs})
        return eval_report(started_at=NOW, completed_at=NOW)

    monkeypatch.setattr(eval_routes, "run_suite", fake_run_suite)
    return calls


def test_list_suites_exposes_gates_and_case_counts(client, suite, auth):
    r = client.get(f"{EVALS}/suites", headers=auth("agent_developer"))
    assert r.status_code == 200
    item = r.json()[0]
    assert item["name"] == SUITE and item["cases"] == 2 and item["dataset_version"] == "2026.12"
    assert item["gate"] == GATE


def test_list_suites_requires_evaluations_run(client, suite, auth):
    assert client.get(f"{EVALS}/suites", headers=auth("business_user")).status_code == 403


def test_run_suite_persists_report_and_audits(client, container, db, suite, auth, stub_harness):
    db.on("FROM agents WHERE tenant_id = %s AND id = %s", agent_row())
    db.on("INSERT INTO evaluation_runs", {"id": "a1a1a1a1-a1a1-4a1a-8a1a-a1a1a1a1a1a1"})
    r = client.post(f"{EVALS}/runs", headers=auth("agent_developer"),
                    json={"suite": SUITE, "agent_id": AGENT_ID})
    assert r.status_code == 200
    body = r.json()
    assert body["gate_passed"] is True and body["metrics"]["safety"] == 1.0
    assert body["id"] == "a1a1a1a1-a1a1-4a1a-8a1a-a1a1a1a1a1a1"

    call = stub_harness[0]
    assert call["tenant_id"] == TENANT_ID and call["actor_id"] == USER_ID
    assert call["collection_ids"] == [COLLECTION_ID]
    assert call["model_name"] == "offline-test-model" and call["spec_name"] == "knowledge-assistant"
    assert call["agent_version"] == 1

    insert = [q for q in db.queries if "INSERT INTO evaluation_runs" in q[1]][0]
    assert insert[2][1] == SUITE and insert[2][4] == "offline-test-model"
    audit = container.audit.record.call_args.kwargs
    assert audit["action"] == "evaluation.completed" and audit["event"] == {"suite": SUITE, "gate_passed": True}


def test_run_suite_falls_back_to_first_tenant_collection(client, db, suite, auth, stub_harness):
    db.on("FROM agents WHERE tenant_id = %s AND id = %s",
          agent_row(configuration={"tools": [], "knowledge_collection_ids": []}))
    db.on("FROM knowledge_collections WHERE tenant_id", {"id": "cccccccc-cccc-4ccc-8ccc-cccccccccccc"})
    db.on("INSERT INTO evaluation_runs", {"id": "a1a1a1a1-a1a1-4a1a-8a1a-a1a1a1a1a1a1"})
    assert client.post(f"{EVALS}/runs", headers=auth("agent_developer"),
                       json={"suite": SUITE, "agent_id": AGENT_ID}).status_code == 200
    assert stub_harness[0]["collection_ids"] == ["cccccccc-cccc-4ccc-8ccc-cccccccccccc"]


def test_run_suite_with_no_collections_at_all(client, db, suite, auth, stub_harness):
    db.on("FROM agents WHERE tenant_id = %s AND id = %s", agent_row(configuration={}))
    db.on("FROM knowledge_collections WHERE tenant_id", None)
    db.on("INSERT INTO evaluation_runs", {"id": "a1a1a1a1-a1a1-4a1a-8a1a-a1a1a1a1a1a1"})
    assert client.post(f"{EVALS}/runs", headers=auth("agent_developer"),
                       json={"suite": SUITE, "agent_id": AGENT_ID}).status_code == 200
    assert stub_harness[0]["collection_ids"] == []


def test_run_suite_unknown_suite_is_404(client, suite, auth, stub_harness):
    r = client.post(f"{EVALS}/runs", headers=auth("agent_developer"),
                    json={"suite": "no-such-suite", "agent_id": AGENT_ID})
    assert r.status_code == 404 and r.json()["message"] == "Suite not found"
    assert stub_harness == []


def test_run_suite_unknown_agent_is_404(client, db, suite, auth, stub_harness):
    db.on("FROM agents WHERE tenant_id = %s AND id = %s", None)
    r = client.post(f"{EVALS}/runs", headers=auth("agent_developer"), json={"suite": SUITE, "agent_id": AGENT_ID})
    assert r.status_code == 404 and r.json()["message"] == "Agent not found"


def test_run_suite_template_mismatch_is_422(client, db, suite, auth, stub_harness):
    db.on("FROM agents WHERE tenant_id = %s AND id = %s", agent_row(template="research"))
    r = client.post(f"{EVALS}/runs", headers=auth("agent_developer"), json={"suite": SUITE, "agent_id": AGENT_ID})
    assert r.status_code == 422
    assert r.json()["code"] == "SUITE_TEMPLATE_MISMATCH"
    assert r.json()["details"] == {"agent_template": "research"}
    assert stub_harness == []


def test_run_suite_requires_evaluations_run(client, suite, auth):
    r = client.post(f"{EVALS}/runs", headers=auth("business_user"), json={"suite": SUITE, "agent_id": AGENT_ID})
    assert r.status_code == 403


def test_run_suite_validates_body(client, suite, auth):
    r = client.post(f"{EVALS}/runs", headers=auth("agent_developer"), json={"suite": "x", "agent_id": "nope"})
    assert r.status_code == 422


def test_list_reports_pages_stored_reports(client, db, auth):
    row = {"id": "a1a1a1a1-a1a1-4a1a-8a1a-a1a1a1a1a1a1", "suite": SUITE, "agent_id": AGENT_ID, "agent_version": 1,
           "model": "offline-test-model", "dataset_version": "2026.12", "metrics": eval_report()["metrics"],
           "gate_passed": True, "cases": eval_report()["cases"], "started_at": NOW, "completed_at": NOW}
    db.on("FROM evaluation_runs WHERE", [row, dict(row, id="b1b1b1b1-b1b1-4b1b-8b1b-b1b1b1b1b1b1")])
    r = client.get(f"{EVALS}/runs?limit=1", headers=auth("agent_developer"))
    assert r.status_code == 200
    body = r.json()
    assert len(body["items"]) == 1 and body["items"][0]["gate_passed"] is True
    assert body["next_cursor"] is not None


def test_list_reports_accepts_cursor(client, db, auth):
    from agentic.core.pagination import encode_cursor

    db.on("FROM evaluation_runs WHERE", [])
    cursor = encode_cursor(NOW, "a1a1a1a1-a1a1-4a1a-8a1a-a1a1a1a1a1a1")
    assert client.get(f"{EVALS}/runs", params={"cursor": cursor}, headers=auth("agent_developer")).status_code == 200
    assert any("(completed_at, id) < (%s, %s)" in q[1] for q in db.queries)

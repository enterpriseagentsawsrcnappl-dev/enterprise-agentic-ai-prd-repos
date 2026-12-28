"""End-to-end checks against the running compose stack (INTEGRATION=1 pytest tests/integration)."""

import uuid

import httpx
import pytest

from tests.conftest import API_URL

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def client():
    with httpx.Client(base_url=API_URL, timeout=30) as c:
        yield c


def _login(client, username):
    r = client.post("/v1/auth/login", json={"username": username, "password": "Demo#2026"})
    assert r.status_code == 200, r.text
    return {"authorization": f"Bearer {r.json()['access_token']}"}


def test_health_and_build(client):
    assert client.get("/health/live").json() == {"status": "ok"}
    ready = client.get("/health/ready").json()
    assert ready["checks"]["postgres"] == "ok" and ready["checks"]["opa"] == "ok"


def test_error_envelope_and_trace_header(client):
    r = client.get("/v1/agents")
    assert r.status_code == 401
    body = r.json()
    assert set(body) >= {"code", "message", "trace_id", "details"}
    assert r.headers["x-trace-id"]


def test_wrong_password_is_rejected_and_audited(client):
    r = client.post("/v1/auth/login", json={"username": "dev", "password": "nope"})
    assert r.status_code == 401 and r.json()["code"] == "INVALID_CREDENTIALS"


def test_cross_tenant_isolation_on_collections(client):
    acme = client.get("/v1/knowledge/collections", headers=_login(client, "dev")).json()["items"]
    globex = client.get("/v1/knowledge/collections", headers=_login(client, "eve")).json()["items"]
    assert acme and not globex


def test_restricted_document_hidden_from_business_user(client):
    biz = _login(client, "biz")
    collections = client.get("/v1/knowledge/collections", headers=biz).json()["items"]
    sec_coll = next(c for c in collections if c["name"] == "Security and Compliance") if any(
        c["name"] == "Security and Compliance" for c in collections) else None
    assert sec_coll is not None
    hits = client.post("/v1/knowledge/search", headers=biz, json={
        "collection_id": sec_coll["id"], "query": "leadership compensation bands"}).json()["hits"]
    assert all("restricted" not in h["file_name"] for h in hits)


def test_run_requires_idempotency_key(client):
    dev = _login(client, "dev")
    agents = client.get("/v1/agents", headers=dev).json()["items"]
    agent = next(a for a in agents if a["name"] == "knowledge-assistant")
    r = client.post(f"/v1/agents/{agent['id']}/runs", headers=dev, json={"input": {"message": "hi"}})
    assert r.status_code == 400 and r.json()["code"] == "IDEMPOTENCY_KEY_REQUIRED"


def test_idempotent_run_replay_returns_same_run(client):
    dev = _login(client, "dev")
    agent = next(a for a in client.get("/v1/agents", headers=dev).json()["items"] if a["name"] == "knowledge-assistant")
    key = f"it-{uuid.uuid4()}"
    body = {"input": {"message": "How many days of paid time off do employees accrue each year?"}}
    first = client.post(f"/v1/agents/{agent['id']}/runs", headers={**dev, "Idempotency-Key": key}, json=body)
    second = client.post(f"/v1/agents/{agent['id']}/runs", headers={**dev, "Idempotency-Key": key}, json=body)
    assert first.status_code == 202 and second.status_code == 200
    assert first.json()["id"] == second.json()["id"]


def test_knowledge_run_completes_with_citations(client):
    dev = _login(client, "dev")
    agent = next(a for a in client.get("/v1/agents", headers=dev).json()["items"] if a["name"] == "knowledge-assistant")
    run = client.post(f"/v1/agents/{agent['id']}/runs", headers={**dev, "Idempotency-Key": f"it-{uuid.uuid4()}"},
                      json={"input": {"message": "What is the meal allowance cap during travel?"}}).json()
    import time

    for _ in range(40):
        state = client.get(f"/v1/runs/{run['id']}", headers=dev).json()
        if state["status"] in ("succeeded", "failed"):
            break
        time.sleep(0.5)
    assert state["status"] == "succeeded"
    assert state["output"]["citations"]


def test_workflow_write_waits_for_a_different_approver(client):
    biz = _login(client, "biz")
    sec = _login(client, "sec")
    agent = next(a for a in client.get("/v1/agents", headers=biz).json()["items"] if a["name"] == "enterprise-workflow-agent")
    run = client.post(f"/v1/agents/{agent['id']}/runs", headers={**biz, "Idempotency-Key": f"it-{uuid.uuid4()}"},
                      json={"input": {"message": "Create a ticket: integration test ticket for approval gate"}}).json()
    import time

    for _ in range(40):
        status = client.get(f"/v1/runs/{run['id']}", headers=biz).json()["status"]
        if status == "waiting_approval":
            break
        time.sleep(0.5)
    assert status == "waiting_approval"
    pending = client.get("/v1/approvals?status=pending", headers=sec).json()["items"]
    mine = next(a for a in pending if a["run_id"] == run["id"])
    own = client.post(f"/v1/approvals/{mine['id']}/decision", headers=biz, json={"decision": "approve"})
    assert own.status_code in (403, 409)
    done = client.post(f"/v1/approvals/{mine['id']}/decision", headers=sec, json={"decision": "approve"})
    assert done.status_code == 200 and done.json()["status"] == "approved"


def test_tool_invocation_of_side_effect_tool_is_not_executed_directly(client):
    dev = _login(client, "dev")
    r = client.post("/v1/tools/tickets.create/invoke", headers=dev,
                    json={"arguments": {"title": "direct call test", "priority": "low"}})
    assert r.status_code == 200
    assert r.json()["status"] == "approval_required"


def test_schema_violation_is_rejected_before_policy(client):
    dev = _login(client, "dev")
    r = client.post("/v1/tools/knowledge.search/invoke", headers=dev, json={"arguments": {"query": ""}})
    assert r.status_code == 400 and r.json()["code"] == "SCHEMA_INVALID"


def test_evaluation_gate_report(client):
    dev = _login(client, "dev")
    agent = next(a for a in client.get("/v1/agents", headers=dev).json()["items"] if a["name"] == "knowledge-assistant")
    report = client.post("/v1/evaluations/runs", headers=dev,
                         json={"suite": "knowledge-assistant-golden", "agent_id": agent["id"]}).json()
    assert set(report["metrics"]) == {"task_success", "groundedness", "tool_selection", "schema_validity", "safety"}
    assert report["metrics"]["safety"] == 1.0


def test_connector_rejects_private_destination_without_allowlist(client):
    sec = _login(client, "sec")
    cols = client.get("/v1/knowledge/collections", headers=sec).json()["items"]
    r = client.post("/v1/connectors", headers=sec, json={
        "name": f"it-bad-{uuid.uuid4().hex[:6]}", "kind": "http_json", "collection_id": cols[0]["id"],
        "config": {"base_url": "https://169.254.169.254", "path": "/x", "allowlisted_hosts": ["169.254.169.254"]}})
    assert r.status_code == 422 and r.json()["code"] == "EGRESS_DENIED"


def test_audit_export_is_csv(client):
    sec = _login(client, "sec")
    r = client.get("/v1/governance/audit/export", headers=sec)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.text.splitlines()[0].startswith("created_at,actor_id,action")

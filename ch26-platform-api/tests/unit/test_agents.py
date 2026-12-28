"""Agent catalogue and lifecycle, runs (idempotent create, list, stream, cancel) and approvals (routes/agents.py)."""

from __future__ import annotations

import pytest

from agentic.core.pagination import encode_cursor
from agentic.platform.api.routes import agents as agents_routes
from tests.unit.platform_fakes import (
    AGENT_ID,
    APPROVAL_ID,
    NOW,
    OTHER_USER_ID,
    RUN_ID,
    TENANT_ID,
    USER_ID,
    agent_row,
    approval_row,
    run_row,
    tool_row,
)

AGENT_BODY = {"name": "policy-helper", "framework": "langgraph", "template": "knowledge"}
AGENT_RUNS = f"/v1/agents/{AGENT_ID}/runs"
RUN_BODY = {"input": {"message": "How many PTO days?"}}
KEY = "idem-key-0001"


@pytest.fixture
def agent(db):
    """The agent the request path resolves to: active, so runs are allowed."""
    db.on("FROM agents WHERE tenant_id = %s AND id = %s", agent_row())
    return agent_row()


def _run_insert_row(status: str = "queued") -> dict:
    return {"id": RUN_ID, "agent_id": AGENT_ID, "status": status, "input": {"message": "hi"}, "output": None,
            "error_code": None, "trace_id": "trace-1", "created_at": NOW, "started_at": None,
            "completed_at": None, "usage": {}}


# ---- agent catalogue -------------------------------------------------------------------------
def test_list_agents_returns_page_with_cursor_when_more_rows(client, db, auth):
    rows = [agent_row(), dict(agent_row(), id="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")]
    db.on("FROM agents WHERE tenant_id = %s ORDER BY", rows)
    r = client.get("/v1/agents?limit=1", headers=auth("business_user"))
    assert r.status_code == 200
    body = r.json()
    assert [a["id"] for a in body["items"]] == [AGENT_ID]
    assert body["next_cursor"] is not None
    limit_param = [q for q in db.queries if "FROM agents WHERE tenant_id = %s ORDER BY" in q[1]][-1][2]
    assert limit_param[-1] == 2  # limit + 1 rows are fetched to detect the next page


def test_list_agents_last_page_has_no_cursor(client, db, auth):
    db.on("FROM agents WHERE tenant_id = %s ORDER BY", [agent_row()])
    body = client.get("/v1/agents", headers=auth("business_user")).json()
    assert body["next_cursor"] is None and len(body["items"]) == 1


def test_list_agents_accepts_cursor_and_uses_keyset_predicate(client, db, auth):
    db.on("FROM agents WHERE tenant_id = %s AND (created_at, id)", [])
    cursor = encode_cursor(NOW, AGENT_ID)
    r = client.get("/v1/agents", params={"cursor": cursor}, headers=auth("business_user"))
    assert r.status_code == 200
    assert any("(created_at, id) < (%s, %s)" in q[1] for q in db.queries)


def test_list_agents_rejects_out_of_range_limit(client, auth):
    r = client.get("/v1/agents?limit=0", headers=auth("business_user"))
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"


def test_create_agent_merges_template_defaults_and_audits(client, container, db, auth):
    db.on("INSERT INTO agents", agent_row(status="draft", version=1))
    r = client.post("/v1/agents", headers=auth("agent_developer"), json=dict(AGENT_BODY, description="d"))
    assert r.status_code == 201
    assert r.json()["status"] == "draft" and r.json()["version"] == 1
    insert = db.queries[-1]
    assert insert[0] == "fetch_one" and "INSERT INTO agents" in insert[1]
    assert insert[2][0] == TENANT_ID and insert[2][1] == "policy-helper"
    audit = container.audit.record.call_args.kwargs
    assert audit["action"] == "agent.created" and audit["actor_id"] == USER_ID


def test_create_agent_with_explicit_configuration_overrides_defaults(client, db, auth):
    db.on("INSERT INTO agents", agent_row(status="draft"))
    body = dict(AGENT_BODY, configuration={"max_steps": 3, "tools": ["knowledge.search"],
                                           "knowledge_collection_ids": []})
    assert client.post("/v1/agents", headers=auth("agent_developer"), json=body).status_code == 201
    import json as _json

    stored = _json.loads(db.queries[-1][2][5])
    assert stored["max_steps"] == 3 and stored["tools"] == ["knowledge.search"]


def test_create_agent_rejects_unsupported_framework_template_pair(client, auth):
    body = dict(AGENT_BODY, framework="strands", template="workflow")
    r = client.post("/v1/agents", headers=auth("agent_developer"), json=body)
    assert r.status_code == 422
    assert r.json()["code"] == "FRAMEWORK_TEMPLATE_UNSUPPORTED"
    assert "strands" in r.json()["message"]


def test_create_agent_name_conflict_is_409(client, db, auth):
    db.on("INSERT INTO agents", None)
    r = client.post("/v1/agents", headers=auth("agent_developer"), json=AGENT_BODY)
    assert r.status_code == 409 and r.json()["code"] == "CONFLICT"


@pytest.mark.parametrize("body", [
    {"name": "A", "framework": "langgraph", "template": "knowledge"},
    {"name": "Bad Name", "framework": "langgraph", "template": "knowledge"},
    {"name": "ok-name", "framework": "autogen", "template": "knowledge"},
])
def test_create_agent_validation_errors_are_422(client, auth, body):
    r = client.post("/v1/agents", headers=auth("agent_developer"), json=body)
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"


def test_get_agent_returns_row(client, db, auth, agent):
    r = client.get(f"/v1/agents/{AGENT_ID}", headers=auth("business_user"))
    assert r.status_code == 200 and r.json()["name"] == "knowledge-assistant"


def test_get_agent_not_found_is_404(client, db, auth):
    db.on("FROM agents WHERE tenant_id = %s AND id = %s", None)
    r = client.get(f"/v1/agents/{AGENT_ID}", headers=auth("business_user"))
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


def test_get_agent_rejects_non_uuid_path(client, auth):
    r = client.get("/v1/agents/not-a-uuid", headers=auth("business_user"))
    assert r.status_code == 422


def test_update_agent_bumps_version_and_returns_to_draft(client, container, db, auth, agent):
    db.on("UPDATE agents SET description", agent_row(status="draft", version=2))
    body = {"description": "new", "configuration": {"max_steps": 5}}
    r = client.patch(f"/v1/agents/{AGENT_ID}", headers=auth("agent_developer"), json=body)
    assert r.status_code == 200
    assert r.json()["version"] == 2 and r.json()["status"] == "draft"
    assert container.audit.record.call_args.kwargs["action"] == "agent.updated"


def test_update_agent_without_configuration_keeps_existing(client, db, auth, agent):
    db.on("UPDATE agents SET description", agent_row(status="draft", version=2))
    r = client.patch(f"/v1/agents/{AGENT_ID}", headers=auth("agent_developer"), json={})
    assert r.status_code == 200
    import json as _json

    assert _json.loads(db.queries[-1][2][1]) == agent["configuration"]


def test_submit_draft_for_approval(client, container, db, auth):
    db.on("FROM agents WHERE tenant_id = %s AND id = %s", agent_row(status="draft"))
    db.on("UPDATE agents SET status = 'pending_approval'", agent_row(status="pending_approval"))
    r = client.post(f"/v1/agents/{AGENT_ID}/submit", headers=auth("agent_developer"))
    assert r.status_code == 200 and r.json()["status"] == "pending_approval"
    assert container.audit.record.call_args.kwargs["action"] == "agent.submitted"


def test_submit_non_draft_is_409(client, db, auth, agent):
    r = client.post(f"/v1/agents/{AGENT_ID}/submit", headers=auth("agent_developer"))
    assert r.status_code == 409
    assert "status is active" in r.json()["message"]


def test_submit_requires_agents_submit_permission(client, db, auth, agent):
    r = client.post(f"/v1/agents/{AGENT_ID}/submit", headers=auth("business_user"))
    assert r.status_code == 403


def test_approve_publishes_pending_agent_and_records_approver(client, container, db, auth):
    db.on("FROM agents WHERE tenant_id = %s AND id = %s", agent_row(status="pending_approval"))
    db.on("UPDATE agents SET status = 'active'", agent_row(status="active"))
    body = {"decision": "publish", "reason": "reviewed"}
    r = client.post(f"/v1/agents/{AGENT_ID}/approve", headers=auth("security_admin"), json=body)
    assert r.status_code == 200 and r.json()["status"] == "active"
    params = [q[2] for q in db.queries if "UPDATE agents SET status = 'active'" in q[1]][0]
    assert params[0] == USER_ID
    audit = container.audit.record.call_args.kwargs
    assert audit["action"] == "agent.publish" and audit["event"] == {"reason": "reviewed"}


def test_approve_reject_returns_agent_to_draft(client, container, db, auth):
    db.on("FROM agents WHERE tenant_id = %s AND id = %s", agent_row(status="pending_approval"))
    db.on("SET status = 'draft', updated_at", agent_row(status="draft"))
    r = client.post(f"/v1/agents/{AGENT_ID}/approve", headers=auth("security_admin"),
                    json={"decision": "reject", "reason": "needs work"})
    assert r.status_code == 200 and r.json()["status"] == "draft"
    assert container.audit.record.call_args.kwargs["action"] == "agent.reject"


def test_approve_only_pending_agents_is_409(client, db, auth, agent):
    r = client.post(f"/v1/agents/{AGENT_ID}/approve", headers=auth("security_admin"), json={"decision": "publish"})
    assert r.status_code == 409 and r.json()["code"] == "CONFLICT"


def test_approve_requires_security_admin(client, db, auth, agent):
    r = client.post(f"/v1/agents/{AGENT_ID}/approve", headers=auth("agent_developer"), json={"decision": "publish"})
    assert r.status_code == 403


def test_agent_tools_lists_only_discoverable_enabled_tools(client, container, db, auth, agent):
    container.gateway.discover.return_value = [{"name": "knowledge.search"}]
    container.registry.effective.return_value = [tool_row("knowledge.search"), tool_row("tickets.create")]
    r = client.get(f"/v1/agents/{AGENT_ID}/tools", headers=auth("business_user"))
    assert r.status_code == 200
    assert [t["name"] for t in r.json()] == ["knowledge.search"]
    ctx, names = container.gateway.discover.call_args.args
    assert names == ("knowledge.search",)
    assert ctx.tenant_id == TENANT_ID and ctx.actor_id == USER_ID and ctx.agent_id == AGENT_ID


# ---- runs: create (idempotent) ---------------------------------------------------------------
def test_create_run_requires_idempotency_key(client, auth, agent):
    r = client.post(AGENT_RUNS, headers=auth("business_user"), json=RUN_BODY)
    assert r.status_code == 400 and r.json()["code"] == "IDEMPOTENCY_KEY_REQUIRED"


def test_create_run_starts_a_queued_run(client, container, db, auth, agent):
    db.on("INSERT INTO agent_runs", _run_insert_row())
    r = client.post(AGENT_RUNS, headers={**auth("business_user"), "Idempotency-Key": KEY}, json=RUN_BODY)
    assert r.status_code == 202
    body = r.json()
    assert body["id"] == RUN_ID and body["status"] == "queued" and body["agent_name"] == "knowledge-assistant"
    insert = [q for q in db.queries if "INSERT INTO agent_runs" in q[1]][0]
    assert insert[2][0] == TENANT_ID and insert[2][3] == KEY
    assert insert[2][6] == USER_ID  # principal defaults to the caller
    container.runtime.submit.assert_called_once_with(RUN_ID)
    assert container.events.emit.call_args.kwargs["event_type"] == "run.queued"
    assert container.audit.record.call_args.kwargs["action"] == "run.created"


def test_create_run_uses_explicit_principal_and_collections(client, container, db, auth, agent):
    db.on("INSERT INTO agent_runs", _run_insert_row())
    body = {"input": {"message": "hi", "principal_id": "customer-42",
                      "collection_ids": ["66666666-6666-4666-8666-666666666666"]}}
    r = client.post(AGENT_RUNS, headers={**auth("business_user"), "Idempotency-Key": KEY}, json=body)
    assert r.status_code == 202
    insert = [q for q in db.queries if "INSERT INTO agent_runs" in q[1]][0]
    assert insert[2][6] == "customer-42"
    container.knowledge.get_collection.assert_called_once_with(TENANT_ID, "66666666-6666-4666-8666-666666666666")


def test_create_run_replay_returns_original_run_with_200(client, db, auth, agent):
    db.on("r.idempotency_key = %s", run_row(status="running"))
    r = client.post(AGENT_RUNS, headers={**auth("business_user"), "Idempotency-Key": KEY}, json=RUN_BODY)
    assert r.status_code == 200
    assert r.json()["id"] == RUN_ID and r.json()["status"] == "running"
    assert not any("INSERT INTO agent_runs" in q[1] for q in db.queries)


def test_create_run_key_reused_for_other_agent_is_409(client, db, auth, agent):
    db.on("r.idempotency_key = %s", run_row(agent_id="99999999-9999-4999-8999-000000000000"))
    r = client.post(AGENT_RUNS, headers={**auth("business_user"), "Idempotency-Key": KEY}, json=RUN_BODY)
    assert r.status_code == 409 and r.json()["code"] == "IDEMPOTENCY_KEY_REUSED"


def test_create_run_on_unpublished_agent_is_409(client, db, auth):
    db.on("FROM agents WHERE tenant_id = %s AND id = %s", agent_row(status="draft"))
    r = client.post(AGENT_RUNS, headers={**auth("business_user"), "Idempotency-Key": KEY}, json=RUN_BODY)
    assert r.status_code == 409 and r.json()["code"] == "AGENT_NOT_PUBLISHED"


def test_create_run_refused_when_concurrent_quota_reached(client, db, auth, agent):
    db.on("count(*) AS n FROM agent_runs", {"n": 4})
    r = client.post(AGENT_RUNS, headers={**auth("business_user"), "Idempotency-Key": KEY}, json=RUN_BODY)
    assert r.status_code == 429
    assert r.json()["code"] == "QUOTA_EXCEEDED"
    assert r.json()["details"] == {"max_concurrent_runs": 4}


def test_create_run_uses_tenant_concurrency_setting(client, db, auth, agent):
    db.on("FROM tenant_settings WHERE tenant_id", {"max_concurrent_runs": 1, "requests_per_minute": 120})
    db.on("count(*) AS n FROM agent_runs", {"n": 1})
    r = client.post(AGENT_RUNS, headers={**auth("business_user"), "Idempotency-Key": KEY}, json=RUN_BODY)
    assert r.status_code == 429 and r.json()["details"] == {"max_concurrent_runs": 1}


def test_create_run_unknown_agent_is_404(client, db, auth):
    db.on("FROM agents WHERE tenant_id = %s AND id = %s", None)
    r = client.post(AGENT_RUNS, headers={**auth("business_user"), "Idempotency-Key": KEY}, json=RUN_BODY)
    assert r.status_code == 404


def test_create_run_collection_not_visible_is_reported(client, container, db, auth, agent):
    from agentic.core.errors import AppError

    container.knowledge.get_collection.side_effect = AppError(404, "NOT_FOUND", "Collection not found")
    body = {"input": {"message": "hi", "collection_ids": ["66666666-6666-4666-8666-666666666666"]}}
    r = client.post(AGENT_RUNS, headers={**auth("business_user"), "Idempotency-Key": KEY}, json=body)
    assert r.status_code == 404 and r.json()["message"] == "Collection not found"


def test_create_run_needs_runs_create_permission(client, auth, agent):
    r = client.post(AGENT_RUNS, headers={**auth("sre"), "Idempotency-Key": KEY}, json=RUN_BODY)
    assert r.status_code == 403


def test_create_run_rejects_empty_message(client, auth, agent):
    r = client.post(AGENT_RUNS, headers={**auth("business_user"), "Idempotency-Key": KEY},
                    json={"input": {"message": ""}})
    assert r.status_code == 422


# ---- runs: read, list, events, cancel --------------------------------------------------------
def test_list_runs_operator_sees_all_tenant_runs(client, db, auth):
    db.on("ORDER BY r.created_at DESC", [run_row(created_by=OTHER_USER_ID)])
    r = client.get("/v1/runs", headers=auth("agent_developer"))
    assert r.status_code == 200
    assert r.json()["items"][0]["id"] == RUN_ID
    assert "created" not in r.json()["items"][0]
    query = [q for q in db.queries if "ORDER BY r.created_at DESC" in q[1]][-1]
    assert "AND r.created_by = %s" not in query[1]


def test_list_runs_user_sees_only_own_runs(client, db, auth):
    db.on("ORDER BY r.created_at DESC", [])
    r = client.get("/v1/runs", headers=auth("business_user"))
    assert r.status_code == 200 and r.json() == {"items": [], "next_cursor": None}
    query = [q for q in db.queries if "ORDER BY r.created_at DESC" in q[1]][-1]
    assert "AND r.created_by = %s" in query[1] and query[2][0] == TENANT_ID and query[2][1] == USER_ID


def test_list_runs_filters_by_status_and_paginates(client, db, auth):
    rows = [run_row(), run_row()]
    db.on("ORDER BY r.created_at DESC", rows)
    r = client.get("/v1/runs?status=queued&limit=1", headers=auth("agent_developer"))
    assert r.status_code == 200
    assert r.json()["next_cursor"] is not None
    query = [q for q in db.queries if "ORDER BY r.created_at DESC" in q[1]][-1]
    assert "r.status = %s" in query[1] and "queued" in query[2]


def test_list_runs_accepts_cursor(client, db, auth):
    from agentic.core.pagination import encode_cursor

    db.on("ORDER BY r.created_at DESC", [])
    cursor = encode_cursor(NOW, RUN_ID)
    assert client.get("/v1/runs", params={"cursor": cursor}, headers=auth("agent_developer")).status_code == 200
    assert any("(r.created_at, r.id) < (%s, %s)" in q[1] for q in db.queries)


def test_list_runs_rejects_unknown_status(client, auth):
    r = client.get("/v1/runs?status=exploded", headers=auth("agent_developer"))
    assert r.status_code == 422


def test_get_run_returns_run_for_owner(client, db, auth):
    db.on("r.id = %s", run_row(created_by=USER_ID))
    r = client.get(f"/v1/runs/{RUN_ID}", headers=auth("business_user"))
    assert r.status_code == 200 and r.json()["id"] == RUN_ID and "created_by" not in r.json()


def test_get_run_hides_other_users_runs_as_404(client, db, auth):
    db.on("r.id = %s", run_row(created_by=OTHER_USER_ID))
    r = client.get(f"/v1/runs/{RUN_ID}", headers=auth("business_user"))
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


def test_get_run_operator_can_read_any_run(client, db, auth):
    db.on("r.id = %s", run_row(created_by=OTHER_USER_ID))
    assert client.get(f"/v1/runs/{RUN_ID}", headers=auth("agent_developer")).status_code == 200


def test_get_run_missing_is_404(client, db, auth):
    db.on("r.id = %s", None)
    assert client.get(f"/v1/runs/{RUN_ID}", headers=auth("platform_admin")).status_code == 404


def test_list_events_pages_by_sequence(client, container, db, auth):
    db.on("r.id = %s", run_row(created_by=USER_ID))
    events = [{"seq": 1, "event_id": "e1e1e1e1-e1e1-4e1e-8e1e-e1e1e1e1e1e1", "event_type": "run.queued",
               "schema_version": "1.0", "occurred_at": NOW, "tenant_id": TENANT_ID, "trace_id": "t",
               "subject": "agent_run", "data": {}}]
    container.events.list.return_value = events
    r = client.get(f"/v1/runs/{RUN_ID}/events?after=0&limit=1", headers=auth("business_user"))
    assert r.status_code == 200
    body = r.json()
    assert body["items"][0]["event_type"] == "run.queued"
    assert body["next_cursor"] == "1"
    kwargs = container.events.list.call_args.kwargs
    assert kwargs["after"] == 0 and kwargs["limit"] == 1


def test_list_events_has_no_cursor_when_page_not_full(client, container, db, auth):
    db.on("r.id = %s", run_row(created_by=USER_ID))
    container.events.list.return_value = []
    body = client.get(f"/v1/runs/{RUN_ID}/events", headers=auth("business_user")).json()
    assert body == {"items": [], "next_cursor": None}


def _frame(seq: int, event_type: str) -> dict:
    return {"seq": seq, "event_id": "e1e1e1e1-e1e1-4e1e-8e1e-e1e1e1e1e1e1", "event_type": event_type,
            "schema_version": "1.0", "occurred_at": NOW.isoformat(), "tenant_id": TENANT_ID, "trace_id": "t",
            "subject": "agent_run", "data": {"n": seq}}


def test_stream_emits_sse_frames_until_terminal_event(client, container, db, auth):
    db.on("r.id = %s", run_row(created_by=USER_ID))
    container.events.list.side_effect = [[_frame(1, "run.queued")], [_frame(2, "run.succeeded")]]
    r = client.get(f"/v1/runs/{RUN_ID}/events/stream", headers=auth("business_user"))
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    # The route's own Cache-Control must survive the app middleware's /v1 default (no-store).
    assert r.headers["cache-control"] == "no-cache"
    assert r.headers["x-accel-buffering"] == "no"
    assert "id: 1\nevent: run.queued\n" in r.text
    assert "id: 2\nevent: run.succeeded\n" in r.text
    assert container.events.list.call_count == 2


def test_stream_resumes_from_last_event_id(client, container, db, auth):
    db.on("r.id = %s", run_row(created_by=USER_ID))
    container.events.list.return_value = [_frame(8, "run.succeeded")]
    headers = {**auth("business_user"), "Last-Event-ID": "7"}
    r = client.get(f"/v1/runs/{RUN_ID}/events/stream", headers=headers)
    assert r.status_code == 200
    assert container.events.list.call_args_list[0].kwargs["after"] == 7


def test_stream_query_after_overrides_last_event_id(client, container, db, auth):
    db.on("r.id = %s", run_row(created_by=USER_ID))
    container.events.list.return_value = [_frame(3, "run.failed")]
    headers = {**auth("business_user"), "Last-Event-ID": "7"}
    client.get(f"/v1/runs/{RUN_ID}/events/stream?after=2", headers=headers)
    assert container.events.list.call_args_list[0].kwargs["after"] == 2


def test_stream_ignores_non_numeric_last_event_id(client, container, db, auth):
    db.on("r.id = %s", run_row(created_by=USER_ID))
    container.events.list.return_value = [_frame(1, "run.succeeded")]
    client.get(f"/v1/runs/{RUN_ID}/events/stream", headers={**auth("business_user"), "Last-Event-ID": "abc"})
    assert container.events.list.call_args_list[0].kwargs["after"] == 0


def test_stream_ends_when_run_is_terminal_without_terminal_event(client, container, db, auth):
    db.on("r.id = %s", run_row(created_by=USER_ID))
    db.on("SELECT status FROM agent_runs", {"status": "failed"})
    container.events.list.return_value = []
    r = client.get(f"/v1/runs/{RUN_ID}/events/stream", headers=auth("business_user"))
    assert r.status_code == 200 and r.text == ""


def test_stream_sends_heartbeat_while_idle(client, container, db, auth, monkeypatch):
    class FakeClock:
        now = 0.0

        @classmethod
        def monotonic(cls) -> float:
            cls.now += 20.0
            return cls.now

        @staticmethod
        def sleep(_seconds: float) -> None:
            return None

    monkeypatch.setattr(agents_routes, "time", FakeClock)
    db.on("r.id = %s", run_row(created_by=USER_ID))
    db.on("SELECT status FROM agent_runs", {"status": "running"})
    container.events.list.side_effect = [[], [_frame(1, "run.succeeded")]]
    r = client.get(f"/v1/runs/{RUN_ID}/events/stream", headers=auth("business_user"))
    assert ": heartbeat\n\n" in r.text
    assert "event: run.succeeded" in r.text


def test_stream_for_unknown_run_is_404(client, db, auth):
    db.on("r.id = %s", None)
    assert client.get(f"/v1/runs/{RUN_ID}/events/stream", headers=auth("business_user")).status_code == 404


def test_cancel_terminal_run_is_409(client, db, auth):
    db.on("r.id = %s", run_row(status="succeeded", created_by=USER_ID))
    r = client.post(f"/v1/runs/{RUN_ID}/cancel", headers=auth("business_user"))
    assert r.status_code == 409 and "already succeeded" in r.json()["message"]


def test_cancel_running_run_sets_cancel_flag(client, db, auth):
    db.on("r.id = %s", run_row(status="running", created_by=USER_ID))
    r = client.post(f"/v1/runs/{RUN_ID}/cancel", headers=auth("business_user"))
    assert r.status_code == 200
    assert db.executed("SET cancel_requested = true")[0][2] == (RUN_ID,)
    assert not db.executed("SET status = 'cancelled'")


def test_cancel_waiting_approval_run_rejects_approvals_and_cancels(client, container, db, auth):
    db.on("r.id = %s", run_row(status="waiting_approval", created_by=USER_ID))
    r = client.post(f"/v1/runs/{RUN_ID}/cancel", headers=auth("business_user"))
    assert r.status_code == 200
    assert db.executed("UPDATE approvals SET status = 'rejected'")
    assert db.executed("SET status = 'cancelled'")
    emitted = container.events.emit.call_args.kwargs
    assert emitted["event_type"] == "run.cancelled" and emitted["data"]["error_code"] == "RUN_CANCELLED"


def test_cancel_requires_runs_cancel_permission(client, db, auth):
    db.on("r.id = %s", run_row(status="running", created_by=USER_ID))
    assert client.post(f"/v1/runs/{RUN_ID}/cancel", headers=auth("sre")).status_code == 403


def test_cancel_unknown_run_is_404(client, db, auth):
    db.on("r.id = %s", None)
    assert client.post(f"/v1/runs/{RUN_ID}/cancel", headers=auth("business_user")).status_code == 404


# ---- approvals -------------------------------------------------------------------------------
def test_list_approvals_defaults_to_pending(client, container, auth):
    container.approvals.list.return_value = {"items": [approval_row()], "next_cursor": None}
    r = client.get("/v1/approvals", headers=auth("business_user"))
    assert r.status_code == 200
    assert r.json()["items"][0]["id"] == APPROVAL_ID
    container.approvals.list.assert_called_once_with(TENANT_ID, "pending", 20, None)


def test_list_approvals_with_status_and_cursor(client, container, auth):
    container.approvals.list.return_value = {"items": [], "next_cursor": None}
    client.get("/v1/approvals?status=approved&limit=5&cursor=abc", headers=auth("business_user"))
    container.approvals.list.assert_called_once_with(TENANT_ID, "approved", 5, "abc")


def test_list_approvals_requires_decide_permission(client, container, auth):
    assert client.get("/v1/approvals", headers=auth("sre")).status_code == 403


def test_decide_approves_and_resumes_waiting_run(client, container, db, auth):
    container.approvals.get.return_value = {"id": APPROVAL_ID, "requested_by": OTHER_USER_ID}
    container.approvals.decide.return_value = approval_row(status="approved")
    db.on("SELECT trace_id, status FROM agent_runs", {"trace_id": "t", "status": "waiting_approval"})
    r = client.post(f"/v1/approvals/{APPROVAL_ID}/decision", headers=auth("business_user"),
                    json={"decision": "approve", "reason": "ok"})
    assert r.status_code == 200 and r.json()["status"] == "approved"
    decide_kwargs = container.approvals.decide.call_args.kwargs
    assert decide_kwargs["decided_by"] == USER_ID and decide_kwargs["decision"] == "approve"
    container.runtime.resume.assert_called_once_with(RUN_ID, {"approval_id": APPROVAL_ID, "status": "approved"})
    audit = container.audit.record.call_args.kwargs
    assert audit["action"] == "approval.approved" and audit["event"]["tool"] == "tickets.create"


def test_decide_rejection_does_not_resume_run_that_is_not_waiting(client, container, db, auth):
    container.approvals.get.return_value = {"id": APPROVAL_ID, "requested_by": OTHER_USER_ID}
    container.approvals.decide.return_value = approval_row(status="rejected")
    db.on("SELECT trace_id, status FROM agent_runs", {"trace_id": "t", "status": "cancelled"})
    r = client.post(f"/v1/approvals/{APPROVAL_ID}/decision", headers=auth("business_user"),
                    json={"decision": "reject", "reason": "no"})
    assert r.status_code == 200
    container.runtime.resume.assert_not_called()
    assert container.audit.record.call_args.kwargs["action"] == "approval.rejected"


def test_decide_refuses_separation_of_duties_violation(client, container, auth):
    container.approvals.get.return_value = {"id": APPROVAL_ID, "requested_by": USER_ID}
    r = client.post(f"/v1/approvals/{APPROVAL_ID}/decision", headers=auth("business_user"),
                    json={"decision": "approve"})
    assert r.status_code == 403 and r.json()["code"] == "SEPARATION_OF_DUTIES"
    container.approvals.decide.assert_not_called()


def test_decide_rejects_invalid_decision_value(client, container, auth):
    r = client.post(f"/v1/approvals/{APPROVAL_ID}/decision", headers=auth("business_user"),
                    json={"decision": "maybe"})
    assert r.status_code == 422


def test_decide_requires_decide_permission(client, container, auth):
    r = client.post(f"/v1/approvals/{APPROVAL_ID}/decision", headers=auth("sre"), json={"decision": "approve"})
    assert r.status_code == 403


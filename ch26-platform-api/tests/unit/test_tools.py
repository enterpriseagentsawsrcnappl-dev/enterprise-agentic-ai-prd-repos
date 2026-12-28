"""Tool registry, direct invocation, invocation log and policy simulation/decisions (routes/tools.py)."""

from __future__ import annotations

from types import SimpleNamespace

from agentic.policy.pdp import PolicyDecision
from tests.unit.platform_fakes import NOW, TENANT_ID, USER_ID, tool_row

TOOLS = "/v1/tools"


def test_list_tools_returns_effective_registry(client, container, auth):
    container.registry.effective.return_value = [tool_row("knowledge.search"), tool_row("tickets.create",
                                                                                          risk="internal_write")]
    r = client.get(TOOLS, headers=auth("agent_developer"))
    assert r.status_code == 200
    assert [t["name"] for t in r.json()["items"]] == ["knowledge.search", "tickets.create"]
    container.registry.effective.assert_called_once_with(TENANT_ID)


def test_list_tools_respects_limit(client, container, auth):
    container.registry.effective.return_value = [tool_row("a.one"), tool_row("b.two")]
    body = client.get(f"{TOOLS}?limit=1", headers=auth("agent_developer")).json()
    assert [t["name"] for t in body["items"]] == ["a.one"]


def test_list_tools_requires_tools_read(client, auth):
    assert client.get(TOOLS, headers=auth("business_user")).status_code == 403


def test_enable_tool_records_actor_and_audits(client, container, auth):
    container.registry.set_enabled.return_value = tool_row("tickets.create", enabled=True)
    r = client.post(f"{TOOLS}/tickets.create/enable", headers=auth("security_admin"))
    assert r.status_code == 200 and r.json()["enabled"] is True
    container.registry.set_enabled.assert_called_once_with(TENANT_ID, "tickets.create", True, USER_ID)
    assert container.audit.record.call_args.kwargs["action"] == "tool.enabled"


def test_disable_tool_records_actor_and_audits(client, container, auth):
    container.registry.set_enabled.return_value = tool_row("tickets.create", enabled=False)
    r = client.post(f"{TOOLS}/tickets.create/disable", headers=auth("platform_admin"))
    assert r.status_code == 200 and r.json()["enabled"] is False
    container.registry.set_enabled.assert_called_once_with(TENANT_ID, "tickets.create", False, USER_ID)
    assert container.audit.record.call_args.kwargs["action"] == "tool.disabled"


def test_enable_and_disable_require_tools_manage(client, container, auth):
    assert client.post(f"{TOOLS}/tickets.create/enable", headers=auth("agent_developer")).status_code == 403
    assert client.post(f"{TOOLS}/tickets.create/disable", headers=auth("agent_developer")).status_code == 403
    container.registry.set_enabled.assert_not_called()


def test_invoke_returns_gateway_outcome(client, container, auth):
    container.gateway.invoke.return_value = SimpleNamespace(as_dict=lambda: {
        "tool": "knowledge.search", "status": "succeeded", "output": {"hits": []},
        "policy_decision": {"decision": "allow", "policy_version": "2026.12.1", "reasons": [], "source": "opa"},
        "duration_ms": 3.2, "error_code": None})
    r = client.post(f"{TOOLS}/knowledge.search/invoke", headers=auth("agent_developer"),
                    json={"arguments": {"query": "pto"}})
    assert r.status_code == 200
    assert r.json()["status"] == "succeeded"
    ctx, name, arguments = container.gateway.invoke.call_args.args
    assert name == "knowledge.search" and arguments == {"query": "pto"}
    assert ctx.tenant_id == TENANT_ID and ctx.actor_id == USER_ID


def test_invoke_context_carries_caller_roles_and_clearance(client, container, auth):
    container.gateway.invoke.return_value = SimpleNamespace(as_dict=lambda: {
        "tool": "knowledge.search", "status": "denied", "output": None,
        "policy_decision": {"decision": "deny", "policy_version": "v", "reasons": ["x"], "source": "opa"},
        "duration_ms": 0.1, "error_code": "POLICY_DENIED"})
    client.post(f"{TOOLS}/knowledge.search/invoke", headers=auth("agent_developer"), json={})
    ctx = container.gateway.invoke.call_args.args[0]
    assert ctx.roles == ("agent_developer",)
    assert "knowledge:read" in ctx.permissions
    assert ctx.allowed_classifications == ("public", "internal", "confidential")


def test_invoke_defaults_to_empty_arguments(client, container, auth):
    container.gateway.invoke.return_value = SimpleNamespace(as_dict=lambda: {
        "tool": "t", "status": "approval_required", "output": None,
        "policy_decision": {"decision": "allow", "policy_version": "v", "reasons": [], "source": "opa"},
        "duration_ms": 0.0, "error_code": None})
    client.post(f"{TOOLS}/tickets.create/invoke", headers=auth("agent_developer"), json={})
    assert container.gateway.invoke.call_args.args[2] == {}


def test_invoke_requires_a_json_body(client, container, auth):
    r = client.post(f"{TOOLS}/tickets.create/invoke", headers=auth("agent_developer"))
    assert r.status_code == 422
    container.gateway.invoke.assert_not_called()


def test_invoke_requires_tools_invoke(client, container, auth):
    r = client.post(f"{TOOLS}/knowledge.search/invoke", headers=auth("sre"), json={})
    assert r.status_code == 403


def test_invocation_log_pages_newest_first(client, db, auth):
    row = {"id": "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee", "tool_name": "knowledge.search", "tool_version": "1.0.0",
           "status": "succeeded", "policy_decision_id": None, "duration_ms": 4, "started_at": NOW,
           "completed_at": NOW, "actor_id": USER_ID}
    db.on("FROM tool_invocations WHERE", [row, dict(row, id="ffffffff-ffff-4fff-8fff-ffffffffffff")])
    r = client.get(f"{TOOLS}/invocations?limit=1", headers=auth("agent_developer"))
    assert r.status_code == 200
    body = r.json()
    assert len(body["items"]) == 1 and body["next_cursor"] is not None


def test_invocation_log_accepts_cursor(client, db, auth):
    from agentic.core.pagination import encode_cursor

    db.on("FROM tool_invocations WHERE", [])
    cursor = encode_cursor(NOW, "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee")
    r = client.get(f"{TOOLS}/invocations", params={"cursor": cursor}, headers=auth("agent_developer"))
    assert r.status_code == 200
    assert any("(started_at, id) < (%s, %s)" in q[1] for q in db.queries)


# ---- policy ----------------------------------------------------------------------------------
def test_policy_info_reports_engine_status(client, container, auth):
    r = client.get("/v1/policies", headers=auth("security_admin"))
    assert r.status_code == 200
    body = r.json()
    assert body["bundle"] == "platform.authz" and body["engine"] == "opa"
    assert body["backend_status"] == "available"
    assert {rule["id"] for rule in body["rules"]} >= {"tenant_mismatch", "policy_unavailable"}


def test_policy_info_reports_unavailable_engine(client, container, auth):
    container.pdp.health.return_value = False
    assert client.get("/v1/policies", headers=auth("security_admin")).json()["backend_status"] == "unavailable"


def test_policy_info_requires_policies_read(client, auth):
    assert client.get("/v1/policies", headers=auth("business_user")).status_code == 403


def test_simulate_tool_denied_explains_reasons(client, container, auth):
    container.registry.get.return_value = tool_row("tickets.create", risk="internal_write")
    container.pdp.decide.return_value = PolicyDecision(allow=False, reasons=("approval_required",),
                                                       policy_version="2026.12.1")
    body = {"subject_roles": ["business_user"], "action": "tool.invoke", "resource": "tickets.create"}
    r = client.post("/v1/policies/simulate", headers=auth("security_admin"), json=body)
    assert r.status_code == 200
    out = r.json()
    assert out["decision"] == "deny" and out["reasons"] == ["approval_required"]
    assert out["explanation"].startswith("This action has side effects")
    policy_input = container.pdp.decide.call_args.args[0]
    assert policy_input["subject"]["tenant_id"] == TENANT_ID
    assert policy_input["resource"]["risk"] == "internal_write"
    container.registry.get.assert_called_once_with(TENANT_ID, "tickets.create")


def test_simulate_allowed_with_risk_override(client, container, auth):
    container.registry.get.return_value = tool_row("tickets.create", risk="read_only")
    container.pdp.decide.return_value = PolicyDecision(allow=True, reasons=(), policy_version="2026.12.1")
    body = {"subject_roles": ["platform_admin"], "action": "tool.invoke", "resource": "tickets.create",
            "risk": "financial", "approved": True}
    out = client.post("/v1/policies/simulate", headers=auth("security_admin"), json=body).json()
    assert out["decision"] == "allow"
    assert out["explanation"] == "Allowed: All checks passed."
    policy_input = container.pdp.decide.call_args.args[0]
    assert policy_input["resource"]["risk"] == "financial"
    assert policy_input["context"]["approved"] is True


def test_simulate_knowledge_read_classification(client, container, auth):
    container.pdp.decide.return_value = PolicyDecision(allow=False, reasons=("classification_not_permitted",),
                                                       policy_version="2026.12.1")
    body = {"subject_roles": ["business_user"], "action": "knowledge.read", "resource": "restricted"}
    out = client.post("/v1/policies/simulate", headers=auth("security_admin"), json=body).json()
    assert out["decision"] == "deny"
    assert "above the caller's clearance" in out["explanation"]
    assert container.pdp.decide.call_args.args[0]["resource"]["classification"] == "restricted"
    container.registry.get.assert_not_called()


def test_simulate_unknown_reason_is_echoed(client, container, auth):
    container.registry.get.return_value = tool_row()
    container.pdp.decide.return_value = PolicyDecision(allow=False, reasons=("novel_reason",), policy_version="v")
    body = {"subject_roles": ["sre"], "action": "tool.discover", "resource": "knowledge.search"}
    out = client.post("/v1/policies/simulate", headers=auth("security_admin"), json=body).json()
    assert out["explanation"] == "novel_reason"


def test_simulate_validates_body(client, auth):
    body = {"subject_roles": [], "action": "tool.invoke", "resource": "x"}
    assert client.post("/v1/policies/simulate", headers=auth("security_admin"), json=body).status_code == 422


def test_simulate_requires_policies_read(client, container, auth):
    body = {"subject_roles": ["sre"], "action": "tool.invoke", "resource": "knowledge.search"}
    assert client.post("/v1/policies/simulate", headers=auth("business_user"), json=body).status_code == 403


def test_recorded_decisions_accept_cursor(client, db, auth):
    from agentic.core.pagination import encode_cursor

    db.on("FROM policy_decisions WHERE", [])
    cursor = encode_cursor(NOW, "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee")
    assert client.get(f"{'/v1/policies'}/decisions", params={"cursor": cursor},
                      headers=auth("security_admin")).status_code == 200
    assert any("(created_at, id) < (%s, %s)" in q[1] for q in db.queries)


def test_recorded_decisions_are_paged(client, db, auth):
    row = {"id": "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee", "subject": USER_ID, "action": "tool.invoke",
           "resource": "tickets.create", "decision": "deny", "policy_version": "v", "reason": "r", "created_at": NOW}
    db.on("FROM policy_decisions WHERE", [row])
    body = client.get("/v1/policies/decisions", headers=auth("security_admin")).json()
    assert body["items"][0]["decision"] == "deny" and body["next_cursor"] is None
    assert db.queries[-1][2][0] == TENANT_ID

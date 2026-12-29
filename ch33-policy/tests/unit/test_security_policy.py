from agentic.core.config import Settings
from agentic.policy.pdp import PolicyDecision, OpaPolicyDecisionPoint, tool_policy_input


SETTINGS = Settings(jwt_secret="test-secret-that-is-long-enough-0123456789")


class _Unreachable:
    pass


def test_policy_input_contains_tenant_and_approval_context():
    tool = {"name": "tickets.create", "tenant_id": "t1", "risk": "internal_write", "required_permissions": ["runs:create"],
            "enabled": True, "trust_level": "first_party"}
    inp = tool_policy_input(action="tool.invoke", tenant_id="t1", user_id="u", roles=["business_user"],
                            permissions={"runs:create"}, allowed_classifications=["internal"], tool=tool, approved=False)
    assert inp["subject"]["tenant_id"] == "t1"
    assert inp["resource"]["risk"] == "internal_write"
    assert inp["context"]["approved"] is False


def test_opa_unavailable_fails_closed():
    pdp = OpaPolicyDecisionPoint("http://127.0.0.1:9", timeout_s=0.2)
    decision = pdp.decide({"action": "tool.invoke"})
    assert isinstance(decision, PolicyDecision)
    assert decision.allow is False
    assert decision.reasons == ("policy_unavailable",)
    assert decision.source == "unavailable"


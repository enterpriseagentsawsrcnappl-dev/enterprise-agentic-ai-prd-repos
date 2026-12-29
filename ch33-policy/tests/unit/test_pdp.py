import httpx
import pytest

from agentic.policy.pdp import OpaPolicyDecisionPoint, PolicyDecision, tool_policy_input

TOOL = {
    "name": "tickets.create",
    "tenant_id": "t1",
    "risk": "internal_write",
    "required_permissions": ["runs:create", "tickets:write"],
    "enabled": True,
    "trust_level": "first_party",
}


def _pdp_with(handler, path="/v1/data/platform/authz/result"):
    """Return a PDP whose HTTP client talks to an in-process handler, never the network."""
    pdp = OpaPolicyDecisionPoint("http://opa.test", timeout_s=0.5, path=path)
    pdp._client = httpx.Client(base_url="http://opa.test", transport=httpx.MockTransport(handler))
    return pdp


def _json_handler(payload, status=200):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = request.read()
        seen["url"] = str(request.url)
        return httpx.Response(status, json=payload)

    handler.seen = seen
    return handler


# ---- decision value object -------------------------------------------------

def test_decision_property_and_as_dict_for_allow():
    d = PolicyDecision(True, ("ok",), "v3")
    assert d.decision == "allow"
    assert d.as_dict() == {"decision": "allow", "policy_version": "v3", "reasons": ["ok"], "source": "opa"}


def test_decision_as_dict_for_deny_from_unavailable_source():
    d = PolicyDecision(False, ("policy_unavailable",), "unknown", source="unavailable")
    assert d.decision == "deny"
    assert d.as_dict()["reasons"] == ["policy_unavailable"]
    assert d.as_dict()["source"] == "unavailable"


# ---- decide() against OPA responses ----------------------------------------

def test_decide_posts_input_and_returns_allow_decision():
    handler = _json_handler({"result": {"allow": True, "reasons": ["role_match"], "policy_version": "2026.12"}})
    pdp = _pdp_with(handler)

    decision = pdp.decide({"action": "tool.invoke"})

    assert handler.seen["url"] == "http://opa.test/v1/data/platform/authz/result"
    assert b'"input"' in handler.seen["body"] and b"tool.invoke" in handler.seen["body"]
    assert decision.allow is True
    assert decision.decision == "allow"
    assert decision.reasons == ("role_match",)
    assert decision.policy_version == "2026.12"
    assert decision.source == "opa"


def test_decide_returns_deny_when_opa_denies():
    pdp = _pdp_with(_json_handler({"result": {"allow": False, "reasons": ["missing_permission"]}}))
    decision = pdp.decide({})
    assert decision.allow is False
    assert decision.reasons == ("missing_permission",)
    assert decision.policy_version == "unknown"  # default when OPA omits it
    assert decision.source == "opa"


def test_decide_uses_custom_path():
    handler = _json_handler({"result": {"allow": True}})
    pdp = _pdp_with(handler, path="/v1/data/custom/allow")
    pdp.decide({})
    assert handler.seen["url"].endswith("/v1/data/custom/allow")


@pytest.mark.parametrize(
    "payload",
    [
        {},  # no result key
        {"result": None},  # undefined rule
        {"result": "allow"},  # not an object
        {"result": {"reasons": []}},  # allow missing
        {"result": {"allow": "yes"}},  # allow not a bool
    ],
)
def test_decide_fails_closed_on_unexpected_shape(payload):
    decision = _pdp_with(_json_handler(payload)).decide({})
    assert decision.allow is False
    assert decision.reasons == ("policy_unavailable",)
    assert decision.source == "unavailable"


def test_decide_fails_closed_on_http_error_status():
    decision = _pdp_with(_json_handler({"error": "boom"}, status=500)).decide({})
    assert decision.allow is False
    assert decision.source == "unavailable"


def test_decide_fails_closed_on_timeout():
    def handler(request):
        raise httpx.ReadTimeout("slow OPA", request=request)

    decision = _pdp_with(handler).decide({})
    assert decision.allow is False
    assert decision.reasons == ("policy_unavailable",)


def test_decide_fails_closed_on_connection_error():
    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    assert _pdp_with(handler).decide({}).allow is False


def test_decide_fails_closed_on_non_json_body():
    def handler(request):
        return httpx.Response(200, content=b"<html>not json</html>")

    decision = _pdp_with(handler).decide({})
    assert decision.allow is False
    assert decision.source == "unavailable"


# ---- health() --------------------------------------------------------------

def test_health_true_on_200():
    pdp = _pdp_with(lambda r: httpx.Response(200, json={}))
    assert pdp.health() is True


def test_health_false_on_non_200():
    pdp = _pdp_with(lambda r: httpx.Response(503))
    assert pdp.health() is False


def test_health_false_when_unreachable():
    def handler(request):
        raise httpx.ConnectError("down", request=request)

    assert _pdp_with(handler).health() is False


# ---- client lifecycle and construction ------------------------------------

def test_http_client_is_created_lazily_and_reused():
    pdp = OpaPolicyDecisionPoint("http://opa.example", timeout_s=2.0)
    assert pdp._client is None
    first = pdp._http()
    assert pdp._http() is first
    assert str(first.base_url).rstrip("/") == "http://opa.example"
    assert first.timeout.read == 2.0
    first.close()


def test_pdp_repr_hides_client():
    pdp = OpaPolicyDecisionPoint("http://opa.example")
    assert "_client" not in repr(pdp)


# ---- tool_policy_input() ---------------------------------------------------

def test_tool_input_describes_tool_resource_and_subject():
    inp = tool_policy_input(
        action="tool.invoke",
        tenant_id="t1",
        user_id="u9",
        roles=("business_user",),
        permissions={"tickets:write", "runs:create"},
        allowed_classifications=["internal"],
        tool=TOOL,
        approved=True,
    )
    assert inp["action"] == "tool.invoke"
    assert inp["subject"] == {
        "user_id": "u9",
        "tenant_id": "t1",
        "roles": ["business_user"],
        "permissions": ["runs:create", "tickets:write"],  # sorted for stable input
    }
    assert inp["resource"] == {
        "type": "tool",
        "id": "tickets.create",
        "tenant_id": "t1",
        "risk": "internal_write",
        "required_permissions": ["runs:create", "tickets:write"],
        "enabled": True,
        "trust_level": "first_party",
    }
    assert inp["context"] == {"approved": True, "allowed_classifications": ["internal"]}


def test_document_input_adds_classification_and_tenant():
    inp = tool_policy_input(
        action="document.read",
        tenant_id="t2",
        user_id="u1",
        roles=[],
        permissions=set(),
        allowed_classifications=("public", "internal"),
        classification="confidential",
    )
    assert inp["resource"] == {"type": "document", "classification": "confidential", "tenant_id": "t2"}
    assert inp["context"]["allowed_classifications"] == ["public", "internal"]
    assert inp["context"]["approved"] is False
    assert inp["subject"]["permissions"] == []


def test_document_input_without_classification_has_no_extra_fields():
    inp = tool_policy_input(
        action="document.read", tenant_id="t2", user_id="u1", roles=["r"],
        permissions=frozenset(), allowed_classifications=[],
    )
    assert inp["resource"] == {"type": "document"}
    assert inp["subject"]["roles"] == ["r"]

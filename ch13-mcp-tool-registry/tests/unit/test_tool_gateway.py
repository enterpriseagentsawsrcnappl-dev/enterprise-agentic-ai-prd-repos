"""Unit tests for the PRD-005 tool gateway: every check in the invocation order, with fakes for
policy (OPA), governance audit and the database. Tool execution is replaced by a fake transport,
so no server, network or service is reached."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from agentic.agent_sdk.contracts import RunContext
from agentic.core.errors import AppError
from agentic.mcp import tool_gateway as tg
from agentic.mcp.registry import ToolRegistry
from agentic.mcp.tool_gateway import MAX_ARGUMENT_BYTES, ToolGateway, ToolOutcome, _digest
from agentic.policy.pdp import PolicyDecision

REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFEST = REPO_ROOT / "mcp_servers" / "manifest.json"
TENANT = "tenant-a"

SEARCH_OUTPUT = {"tickets": [{"id": "TKT-1001", "title": "VPN drops", "status": "open"}]}
CREATE_OUTPUT = {"ticket": {"id": "TKT-1002", "title": "New printer ticket", "status": "open"}}


# --- fakes ------------------------------------------------------------------------

class FakeDB:
    def __init__(self) -> None:
        self.tool_states: dict[str, dict[str, bool]] = {}
        self.decisions: list[tuple] = []
        self.invocations: list[tuple] = []
        self._next_decision = 0

    def fetch_all(self, sql, params=()):
        return [{"tool_name": n, "enabled": e} for n, e in self.tool_states.get(params[0], {}).items()]

    def fetch_one(self, sql, params=()):
        assert "INSERT INTO policy_decisions" in sql
        self._next_decision += 1
        self.decisions.append(params)
        return {"id": f"dec-{self._next_decision}"}

    def execute(self, sql, params=()):
        if "INSERT INTO tool_invocations" in sql:
            self.invocations.append(params)
            return 1
        if "INSERT INTO tool_states" in sql:
            tenant_id, name, enabled, _ = params
            self.tool_states.setdefault(tenant_id, {})[name] = enabled
            return 1
        raise AssertionError(sql)


class FakeAudit:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def record(self, **kwargs):
        self.events.append(kwargs)


class FakePDP:
    """Stands in for the OPA client. Returns a scripted decision and records each input."""

    def __init__(self, decision: PolicyDecision | None = None) -> None:
        self.decision = decision or PolicyDecision(True, (), "policy-v1")
        self.inputs: list[dict] = []

    def decide(self, policy_input):
        self.inputs.append(policy_input)
        return self.decision


class FakeTransport:
    """Stands in for the in-process transport. behaviour(arguments, context) produces the result."""

    def __init__(self, behaviour) -> None:
        self.behaviour = behaviour
        self.calls: list[tuple[dict, dict]] = []

    def call(self, tool, arguments, context):
        self.calls.append((dict(arguments), dict(context)))
        return self.behaviour(arguments, context)


def _ctx(events: list | None = None) -> RunContext:
    return RunContext(
        tenant_id=TENANT, actor_id="user-1", roles=("analyst",), permissions=frozenset({"runs:read"}),
        allowed_classifications=("internal",), trace_id="trace-1", run_id="run-1",
        emit=lambda kind, data: (events if events is not None else []).append((kind, data)),
    )


def _gateway(db: FakeDB, pdp: FakePDP, manifest: Path = MANIFEST) -> tuple[ToolGateway, FakeAudit]:
    audit = FakeAudit()
    registry = ToolRegistry(db, manifest)
    return ToolGateway(db, registry, pdp, audit), audit


def _manifest_with_tool(tmp_path: Path, name: str, **overrides) -> Path:
    data = json.loads(MANIFEST.read_text())
    for tool in data["tools"]:
        if tool["name"] == name:
            tool.update(overrides)
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(data))
    return path


@pytest.fixture
def transport(monkeypatch):
    """Default fake transport: tickets.search returns a valid result."""
    fake = FakeTransport(lambda args, ctx: SEARCH_OUTPUT)
    monkeypatch.setattr(tg, "transport_for", lambda tool: fake)
    return fake


def _use(monkeypatch, behaviour) -> FakeTransport:
    fake = FakeTransport(behaviour)
    monkeypatch.setattr(tg, "transport_for", lambda tool: fake)
    return fake


SEARCH_ARGS = {"query": "vpn"}


# --- happy path and audit ---------------------------------------------------------------

def test_allowed_read_only_call_executes_and_is_fully_recorded(transport):
    db, pdp = FakeDB(), FakePDP()
    gateway, audit = _gateway(db, pdp)
    events: list = []
    ctx = _ctx(events)

    outcome = gateway.invoke(ctx, "tickets.search", SEARCH_ARGS)

    assert isinstance(outcome, ToolOutcome)
    assert outcome.status == "succeeded"
    assert outcome.output == SEARCH_OUTPUT
    assert outcome.error_code is None
    assert outcome.policy_decision["decision"] == "allow"
    # the platform passes its own context to the transport
    [(args, context)] = transport.calls
    assert args == SEARCH_ARGS
    assert context == {"tenant_id": TENANT, "user_id": "user-1", "roles": ["analyst"], "run_id": "run-1"}
    # policy saw the tool and the subject, with approved defaulting to false
    policy_input = pdp.inputs[-1]
    assert policy_input["action"] == "tool.invoke"
    assert policy_input["resource"]["id"] == "tickets.search"
    assert policy_input["subject"]["tenant_id"] == TENANT
    assert policy_input["context"]["approved"] is False
    # decision and invocation are persisted, audit written, run events emitted
    assert db.decisions and db.decisions[0][2:5] == ("tool.invoke", "tickets.search", "allow")
    [invocation] = db.invocations
    assert invocation[0] == TENANT and invocation[4] == "succeeded" and invocation[5] == _digest(SEARCH_ARGS)
    assert audit.events[-1]["action"] == "tool.succeeded"
    assert audit.events[-1]["resource_id"] == "tickets.search"
    assert [k for k, _ in events] == ["tool.call.requested", "policy.decision", "tool.call.completed"]
    assert ctx.usage.tool_calls == 1
    assert ctx.tools_called == [("tickets.search", "read_only", "succeeded")]


def test_outcome_as_dict_exposes_the_public_shape(transport):
    gateway, _ = _gateway(FakeDB(), FakePDP())
    data = gateway.invoke(_ctx(), "tickets.search", SEARCH_ARGS).as_dict()
    assert set(data) == {"tool", "status", "output", "policy_decision", "duration_ms", "error_code"}
    assert data["status"] == "succeeded"


def test_registry_property_exposes_the_loaded_registry():
    gateway, _ = _gateway(FakeDB(), FakePDP())
    assert gateway.registry.manifest_names()[0] == "knowledge.search"


def test_digest_is_order_independent_and_content_sensitive():
    assert _digest({"a": 1, "b": 2}) == _digest({"b": 2, "a": 1})
    assert _digest({"a": 1}) != _digest({"a": 2})


# --- registry and tenant enablement -------------------------------------------------------

def test_unknown_tool_is_404_before_any_policy_check():
    db, pdp = FakeDB(), FakePDP()
    gateway, _ = _gateway(db, pdp)
    with pytest.raises(AppError) as exc:
        gateway.invoke(_ctx(), "ghost.tool", {})
    assert exc.value.status_code == 404
    assert pdp.inputs == []


def test_tenant_disabled_tool_is_denied_without_asking_policy_or_running(transport):
    db, pdp = FakeDB(), FakePDP()
    db.tool_states[TENANT] = {"tickets.search": False}
    gateway, _ = _gateway(db, pdp)

    outcome = gateway.invoke(_ctx(), "tickets.search", SEARCH_ARGS)

    assert outcome.status == "denied"
    assert outcome.output is None
    assert outcome.policy_decision["reasons"] == ["tool_disabled"]
    assert outcome.policy_decision["source"] == "registry"
    assert pdp.inputs == []
    assert transport.calls == []


# --- argument validation ------------------------------------------------------------------

def test_arguments_failing_the_input_schema_are_rejected_before_policy(transport):
    db, pdp = FakeDB(), FakePDP()
    gateway, _ = _gateway(db, pdp)
    with pytest.raises(AppError) as exc:
        gateway.invoke(_ctx(), "tickets.search", {"status": "open"})  # query is required
    assert exc.value.status_code == 400
    assert exc.value.code == "SCHEMA_INVALID"
    assert exc.value.details["path"] == []
    assert "query" in exc.value.details["message"]
    assert pdp.inputs == [] and transport.calls == []


def test_enum_violation_reports_the_offending_path(transport):
    gateway, _ = _gateway(FakeDB(), FakePDP())
    with pytest.raises(AppError) as exc:
        gateway.invoke(_ctx(), "tickets.search", {"query": "vpn", "status": "archived"})
    assert exc.value.code == "SCHEMA_INVALID"
    assert exc.value.details["path"] == ["status"]


def test_oversized_arguments_are_rejected_with_413(transport):
    gateway, _ = _gateway(FakeDB(), FakePDP())
    huge = {"query": "x" * (MAX_ARGUMENT_BYTES + 10)}
    with pytest.raises(AppError) as exc:
        gateway.invoke(_ctx(), "tickets.search", huge)
    assert exc.value.status_code == 413
    assert exc.value.code == "PAYLOAD_TOO_LARGE"


# --- policy decisions ------------------------------------------------------------------------

def test_policy_deny_blocks_execution_and_records_the_decision(monkeypatch):
    fake = _use(monkeypatch, lambda a, c: pytest.fail("denied call must not execute"))
    db = FakeDB()
    pdp = FakePDP(PolicyDecision(False, ("role_missing",), "policy-v1"))
    gateway, audit = _gateway(db, pdp)

    outcome = gateway.invoke(_ctx(), "tickets.search", SEARCH_ARGS)

    assert outcome.status == "denied"
    assert outcome.policy_decision["reasons"] == ["role_missing"]
    assert fake.calls == []
    assert db.decisions[0][2:5] == ("tool.invoke", "tickets.search", "deny")
    assert audit.events[-1]["action"] == "tool.denied"


def test_policy_outage_fails_closed_as_denied(monkeypatch):
    _use(monkeypatch, lambda a, c: pytest.fail("must not execute while policy is unavailable"))
    pdp = FakePDP(PolicyDecision(False, ("policy_unavailable",), "unknown", source="unavailable"))
    gateway, _ = _gateway(FakeDB(), pdp)
    outcome = gateway.invoke(_ctx(), "tickets.search", SEARCH_ARGS)
    assert outcome.status == "denied"
    assert outcome.policy_decision["source"] == "unavailable"


def test_side_effect_without_approval_stops_at_approval_required(monkeypatch):
    fake = _use(monkeypatch, lambda a, c: pytest.fail("must not create without a human decision"))
    pdp = FakePDP(PolicyDecision(False, ("approval_required",), "policy-v1"))
    gateway, audit = _gateway(FakeDB(), pdp)

    outcome = gateway.invoke(_ctx(), "tickets.create", {"title": "New printer", "priority": "low"})

    assert outcome.status == "approval_required"
    assert outcome.output is None
    assert fake.calls == []
    assert audit.events[-1]["action"] == "tool.approval_required"


def test_mixed_denial_reasons_are_a_hard_denial_not_an_approval_request(monkeypatch):
    _use(monkeypatch, lambda a, c: pytest.fail("must not execute"))
    pdp = FakePDP(PolicyDecision(False, ("approval_required", "classification_forbidden"), "policy-v1"))
    gateway, _ = _gateway(FakeDB(), pdp)
    outcome = gateway.invoke(_ctx(), "tickets.create", {"title": "New printer", "priority": "low"})
    assert outcome.status == "denied"


def test_approved_flag_is_forwarded_to_policy_as_defence_in_depth(monkeypatch):
    _use(monkeypatch, lambda a, c: CREATE_OUTPUT)
    pdp = FakePDP()
    gateway, _ = _gateway(FakeDB(), pdp)

    outcome = gateway.invoke(_ctx(), "tickets.create", {"title": "New printer", "priority": "low"},
                             approved=True)

    assert outcome.status == "succeeded"
    assert pdp.inputs[-1]["context"]["approved"] is True
    assert outcome.output == CREATE_OUTPUT


def test_side_effect_tool_executes_once_a_human_has_approved(monkeypatch):
    fake = _use(monkeypatch, lambda a, c: CREATE_OUTPUT)
    gateway, audit = _gateway(FakeDB(), FakePDP())
    ctx = _ctx()
    outcome = gateway.invoke(ctx, "tickets.create", {"title": "New printer", "priority": "low"}, approved=True)
    assert outcome.status == "succeeded"
    assert len(fake.calls) == 1
    assert ctx.tools_called == [("tickets.create", "internal_write", "succeeded")]
    assert audit.events[-1]["event"]["risk"] == "internal_write"


# --- execution failures --------------------------------------------------------------------------

def test_transport_exception_is_reported_without_leaking_its_text(monkeypatch):
    def boom(args, ctx):
        raise RuntimeError("secret internal stack detail")

    _use(monkeypatch, boom)
    db = FakeDB()
    gateway, _ = _gateway(db, FakePDP())

    outcome = gateway.invoke(_ctx(), "tickets.search", SEARCH_ARGS)

    assert outcome.status == "failed"
    assert outcome.error_code == "TOOL_FAILED"
    assert outcome.output is None
    assert "secret" not in json.dumps(outcome.as_dict())
    assert db.invocations[-1][4] == "failed"


def test_slow_tool_is_cut_off_at_its_timeout(tmp_path, monkeypatch):
    release = threading.Event()

    def slow(args, ctx):
        release.wait(timeout=5)
        return SEARCH_OUTPUT

    _use(monkeypatch, slow)
    path = _manifest_with_tool(tmp_path, "tickets.search", timeout_ms=50)
    gateway, _ = _gateway(FakeDB(), FakePDP(), manifest=path)
    try:
        outcome = gateway.invoke(_ctx(), "tickets.search", SEARCH_ARGS)
    finally:
        release.set()
    assert outcome.status == "failed"
    assert outcome.error_code == "TOOL_TIMEOUT"
    assert outcome.output is None


def test_output_over_the_declared_size_limit_is_rejected(tmp_path, monkeypatch):
    _use(monkeypatch, lambda a, c: SEARCH_OUTPUT)
    path = _manifest_with_tool(tmp_path, "tickets.search", max_output_bytes=10)
    gateway, _ = _gateway(FakeDB(), FakePDP(), manifest=path)
    outcome = gateway.invoke(_ctx(), "tickets.search", SEARCH_ARGS)
    assert outcome.status == "failed"
    assert outcome.error_code == "TOOL_OUTPUT_TOO_LARGE"


def test_output_that_breaks_the_output_schema_is_rejected(monkeypatch):
    _use(monkeypatch, lambda a, c: {"unexpected": True})
    gateway, _ = _gateway(FakeDB(), FakePDP())
    outcome = gateway.invoke(_ctx(), "tickets.search", SEARCH_ARGS)
    assert outcome.status == "failed"
    assert outcome.error_code == "TOOL_OUTPUT_INVALID"
    assert outcome.output is None


def test_valid_output_is_returned_as_plain_json(monkeypatch):
    class Odd:
        def __str__(self):
            return "odd"

    _use(monkeypatch, lambda a, c: {"tickets": [{"id": "TKT-1", "title": "t", "status": "open", "extra": Odd()}]})
    gateway, _ = _gateway(FakeDB(), FakePDP())
    outcome = gateway.invoke(_ctx(), "tickets.search", SEARCH_ARGS)
    assert outcome.status == "succeeded"
    assert outcome.output["tickets"][0]["extra"] == "odd"


def test_finish_defaults_a_failed_status_without_code_to_tool_failed():
    db, pdp = FakeDB(), FakePDP()
    gateway, _ = _gateway(db, pdp)
    tool = gateway.registry.get(TENANT, "tickets.search")
    outcome = gateway._finish(_ctx(), tool, "failed", None, {"decision": "allow", "reasons": []},
                              0.0, "digest", None)
    assert outcome.error_code == "TOOL_FAILED"


# --- discovery -----------------------------------------------------------------------------------

def test_discover_lists_only_enabled_configured_and_allowed_tools():
    db = FakeDB()
    db.tool_states[TENANT] = {"tickets.create": False}  # disabled for this tenant

    class SelectivePDP(FakePDP):
        def decide(self, policy_input):
            name = policy_input["resource"]["id"]
            allow = name != "web.fetch"  # policy hides web.fetch from this subject
            return PolicyDecision(allow, () if allow else ("role_missing",), "policy-v1")

    gateway, _ = _gateway(db, SelectivePDP())
    visible = gateway.discover(_ctx(), ("tickets.search", "tickets.create", "web.fetch"))

    names = [t["name"] for t in visible]
    assert names == ["tickets.search"]
    assert set(visible[0]) == {"name", "version", "risk", "description"}


def test_discover_skips_tools_outside_the_agent_configuration():
    gateway, _ = _gateway(FakeDB(), FakePDP())
    names = [t["name"] for t in gateway.discover(_ctx(), ("tickets.search",))]
    assert "knowledge.search" not in names


def test_discover_asks_policy_with_discover_action_only():
    pdp = FakePDP()
    gateway, _ = _gateway(FakeDB(), pdp)
    gateway.discover(_ctx(), ("tickets.search",))
    assert pdp.inputs and all(p["action"] == "tool.discover" for p in pdp.inputs)


def test_discover_with_empty_configuration_returns_nothing():
    pdp = FakePDP()
    gateway, _ = _gateway(FakeDB(), pdp)
    assert gateway.discover(_ctx(), ()) == []
    assert pdp.inputs == []


# --- tenant enablement through the gateway -------------------------------------------------------

def test_enabling_a_tool_for_one_tenant_does_not_enable_it_for_another(transport):
    db = FakeDB()
    gateway, _ = _gateway(db, FakePDP())
    gateway.registry.set_enabled(TENANT, "tickets.search", False, actor_id="admin")

    other = RunContext(tenant_id="tenant-b", actor_id="u2", roles=(), permissions=frozenset(),
                       allowed_classifications=("internal",), trace_id="t2")
    assert gateway.invoke(other, "tickets.search", SEARCH_ARGS).status == "succeeded"
    assert gateway.invoke(_ctx(), "tickets.search", SEARCH_ARGS).status == "denied"

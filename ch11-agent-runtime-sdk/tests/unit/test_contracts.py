import pytest

from agentic.agent_sdk.contracts import (
    RISK_LEVELS,
    SIDE_EFFECT_RISKS,
    AgentResult,
    AgentSpec,
    BudgetExceeded,
    RunCancelled,
    RunContext,
    RunState,
    ToolSpec,
    Usage,
    validate_result,
)


def _ctx(**kw):
    base = dict(
        tenant_id="t1",
        actor_id="u1",
        roles=("analyst",),
        permissions=frozenset({"agent:run"}),
        allowed_classifications=("internal",),
        trace_id="trace",
        token_budget=100,
    )
    base.update(kw)
    return RunContext(**base)


def test_run_state_values_are_the_wire_strings():
    assert RunState("waiting_approval") is RunState.WAITING_APPROVAL
    assert RunState.SUCCEEDED == "succeeded"
    assert {s.value for s in RunState} == {
        "queued", "running", "waiting_approval", "succeeded", "failed", "cancelled",
    }


def test_side_effect_risks_are_subset_of_risk_levels():
    assert set(SIDE_EFFECT_RISKS) < set(RISK_LEVELS)
    assert "read_only" not in SIDE_EFFECT_RISKS


def test_agent_spec_defaults_and_immutability():
    spec = AgentSpec(name="a", template="research", framework="strands", system_prompt="p")
    assert spec.max_steps == 8
    assert spec.token_budget == 20000
    assert spec.memory_enabled is True
    assert spec.tools == () and spec.collection_ids == ()
    with pytest.raises(Exception):
        spec.name = "changed"  # frozen dataclass


def test_tool_spec_is_enabled_by_default():
    tool = ToolSpec(
        name="search", version="1", risk="read_only", description="d",
        input_schema={}, output_schema={}, required_permissions=(), timeout_ms=100, max_output_bytes=10,
    )
    assert tool.enabled is True


def test_usage_totals_and_serialisation_rounds_values():
    usage = Usage(model_calls=2, tool_calls=1, prompt_tokens=30, completion_tokens=12,
                  latency_ms=12.3456, estimated_cost_usd=0.00123456789)
    assert usage.total_tokens == 42
    assert usage.as_dict() == {
        "model_calls": 2,
        "tool_calls": 1,
        "prompt_tokens": 30,
        "completion_tokens": 12,
        "estimated_cost_usd": 0.001235,
        "latency_ms": 12.35,
    }


def test_usage_defaults_are_zero():
    assert Usage().as_dict()["model_calls"] == 0
    assert Usage().total_tokens == 0


def test_check_cancel_is_silent_until_cancelled():
    flag = {"cancelled": False}
    ctx = _ctx(is_cancelled=lambda: flag["cancelled"])
    ctx.check_cancel()  # no raise
    flag["cancelled"] = True
    with pytest.raises(RunCancelled, match="cancelled by request"):
        ctx.check_cancel()


def test_check_budget_allows_exact_budget_and_rejects_overrun():
    ctx = _ctx(token_budget=100)
    ctx.usage.prompt_tokens = 60
    ctx.check_budget(extra_tokens=40)  # exactly at budget is allowed
    with pytest.raises(BudgetExceeded, match="token budget of 100 exceeded"):
        ctx.check_budget(extra_tokens=41)


def test_event_forwards_to_emit_sink():
    seen = []
    ctx = _ctx(emit=lambda t, d: seen.append((t, d)))
    ctx.event("run.step", {"n": 1})
    assert seen == [("run.step", {"n": 1})]


def test_default_context_emit_and_cancel_are_noops():
    ctx = _ctx()
    ctx.event("anything", {})  # does not raise
    ctx.check_cancel()
    assert ctx.tools_called == []


def test_validate_result_accepts_well_formed_output():
    validate_result(AgentResult(output={"answer": "ok", "citations": [{"id": "c1"}]}))


def test_validate_result_requires_citations_list():
    with pytest.raises(ValueError, match="citations"):
        validate_result(AgentResult(output={"answer": "ok", "citations": "none"}))
    with pytest.raises(ValueError, match="citations"):
        validate_result(AgentResult(output={"answer": "ok"}))


def test_agent_result_defaults():
    result = AgentResult(output={})
    assert result.grounded is True
    assert result.notes == ()

import pytest

from agentic.agent_sdk.contracts import AgentResult, BudgetExceeded, RunContext, validate_result


def _ctx(**kw):
    base = dict(tenant_id="t", actor_id="u", roles=(), permissions=frozenset(),
                allowed_classifications=("internal",), trace_id="x", token_budget=100)
    base.update(kw)
    return RunContext(**base)


def test_budget_enforced_on_context():
    ctx = _ctx(token_budget=10)
    ctx.usage.prompt_tokens = 20
    with pytest.raises(BudgetExceeded):
        ctx.check_budget()


def test_output_contract_validation():
    validate_result(AgentResult(output={"answer": "a", "citations": []}))
    with pytest.raises(ValueError):
        validate_result(AgentResult(output={"answer": 1, "citations": []}))


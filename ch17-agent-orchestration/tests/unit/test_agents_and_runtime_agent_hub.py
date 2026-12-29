from agentic.agents.common import verify_grounding
from agentic.agents.registry import FRAMEWORK_SUPPORT, default_configuration, supports
from agentic.agent_sdk.contracts import RunContext
from agentic.agents.research_agent import split_subquestions


def _ctx(**kw):
    base = dict(tenant_id="t", actor_id="u", roles=(), permissions=frozenset(),
                allowed_classifications=("internal",), trace_id="x", token_budget=100)
    base.update(kw)
    return RunContext(**base)


def test_grounding_fails_on_bad_citation_and_passes_on_good_one():
    blocks = [("1", "src", "Sixteen weeks of paid parental leave are provided.")]
    assert verify_grounding("Parental leave is sixteen weeks. [1]", blocks)[0] is True
    assert verify_grounding("Parental leave is sixteen weeks. [9]", blocks)[0] is False
    assert verify_grounding("Unrelated claim about rockets. [1]", blocks)[0] is False


def test_framework_parity_matrix_blocks_strands_workflow():
    assert supports("strands", "knowledge") and not supports("strands", "workflow")
    assert FRAMEWORK_SUPPORT["langgraph"] >= {"research", "workflow", "knowledge"}


def test_split_subquestions_limits_and_fallback():
    parts = split_subquestions("What is the data residency policy and what is the availability objective?")
    assert 1 <= len(parts) <= 3
    assert split_subquestions("hi") == ["hi"]


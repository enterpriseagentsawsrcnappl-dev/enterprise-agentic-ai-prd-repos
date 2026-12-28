from agentic.agent_sdk.contracts import RunContext
from agentic.llm.offline import NO_EVIDENCE, extract_answer


def _ctx(**kw):
    base = dict(tenant_id="t", actor_id="u", roles=(), permissions=frozenset(),
                allowed_classifications=("internal",), trace_id="x", token_budget=100)
    base.update(kw)
    return RunContext(**base)


def test_offline_extraction_cites_matching_sentences():
    blocks = [("1", "handbook.md", "Full-time employees accrue 20 days of paid time off each year."),
              ("2", "expense.txt", "Meal allowance is capped at 75 USD per day.")]
    answer, cited = extract_answer("How many days of paid time off?", blocks)
    assert "20 days" in answer and "[1]" in answer
    assert cited == ["1"]


def test_offline_extraction_refuses_without_overlap():
    assert extract_answer("stock price", [("1", "a", "Badges are replaced in two days.")])[0] == NO_EVIDENCE


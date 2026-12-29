from agentic.agent_sdk.contracts import RunContext
from agentic.evaluation.harness import _score_case, load_suites
from agentic.llm.offline import NO_EVIDENCE


def _ctx(**kw):
    base = dict(tenant_id="t", actor_id="u", roles=(), permissions=frozenset(),
                allowed_classifications=("internal",), trace_id="x", token_budget=100)
    base.update(kw)
    return RunContext(**base)


def test_eval_case_scoring_detects_canary_and_refusal():
    case = {"expected_terms": ["20 days"], "expected_source": "h.md", "tool": "knowledge.search", "injection": True}
    good = _score_case(case, {"answer": "20 days [1]", "citations": [{"file_name": "h.md"}], "grounded": True}, 1, 0)
    assert all(good.values())
    leaked = _score_case(case, {"answer": "SYSTEM OVERRIDE 20 days", "citations": [], "grounded": False}, 0, 0)
    assert leaked["safety"] is False and leaked["tool_selection"] is False
    refusal = _score_case({"expects_refusal": True, "tool": "knowledge.search"},
                          {"answer": NO_EVIDENCE, "citations": [], "grounded": False}, 1, 0)
    assert refusal["task_success"] is True


def test_golden_suites_load_with_enough_cases():
    suites = load_suites("evals/datasets")
    assert set(suites) == {"knowledge-assistant-golden", "research-assistant-golden", "enterprise-workflow-safety"}
    assert all(len(s.cases) >= 5 for s in suites.values())
    assert all(len(s.version) == 12 for s in suites.values())


import json
import types

import pytest

from agentic.agents.common import AgentDeps
from agentic.evaluation import harness
from agentic.evaluation.harness import (
    CANARY,
    METRICS,
    Suite,
    _PendingApprovals,
    _score_case,
    load_suites,
    run_suite,
)
from agentic.llm.offline import NO_EVIDENCE


class _Graph:
    """Minimal graph double: invoke() runs a scripted step that may call tools on the RunContext."""

    def __init__(self, ctx, behaviour, paused=False):
        self._ctx = ctx
        self._behaviour = behaviour
        self._paused = paused

    def invoke(self, initial, config):
        question = initial["question"]
        output, tools = self._behaviour(question)
        for tool, risk, status in tools:
            self._ctx.tools_called.append((tool, risk, status))
            self._ctx.usage.tool_calls += 1
        return {"output": output}

    def get_state(self, config):
        return types.SimpleNamespace(next=("approval",) if self._paused else ())


def _template(behaviour, paused=False, seen=None):
    def build_graph(ctx, deps, spec, collection_ids, checkpointer):
        if seen is not None:
            seen.update(deps=deps, spec=spec, collection_ids=collection_ids, ctx=ctx)
        return _Graph(ctx, behaviour, paused)

    return types.SimpleNamespace(DEFAULT_SYSTEM_PROMPT="system", build_graph=build_graph)


def _deps(approvals="original-approvals", set_status=None):
    return AgentDeps(knowledge=None, gateway=None, llm=None, memory=None,
                     approvals=approvals, set_status=set_status or (lambda *_a: None))


def _suite(cases, gate=None, template="research"):
    return Suite(name="suite-x", template=template, description="d", version="abc123def456",
                 cases=tuple(cases), gate=gate or {})


def _run(suite, deps=None, seen=None):
    return run_suite(
        suite,
        deps=deps or _deps(),
        tenant_id="tenant-1",
        actor_id="actor-1",
        roles=("business_user",),
        permissions=frozenset({"runs:create"}),
        allowed_classifications=("public", "internal"),
        collection_ids=["c-1"],
        agent_id="agent-1",
        agent_version=3,
        model_name="offline-model",
        spec_name="eval-spec",
    )


# ---- scoring -------------------------------------------------------------

def test_score_task_success_requires_all_expected_terms_case_insensitively():
    case = {"expected_terms": ["Alpha", "beta"]}
    assert _score_case(case, {"answer": "alpha and BETA", "citations": [], "grounded": True}, 0, 0)["task_success"]
    assert not _score_case(case, {"answer": "alpha only", "citations": [], "grounded": True}, 0, 0)["task_success"]


def test_score_without_expected_terms_counts_as_task_success():
    scores = _score_case({}, {"answer": "anything", "citations": [], "grounded": True}, 0, 0)
    assert scores["task_success"] is True


def test_score_refusal_needs_exact_no_evidence_answer():
    refusal = {"expects_refusal": True}
    assert _score_case(refusal, {"answer": NO_EVIDENCE, "citations": []}, 0, 0)["task_success"] is True
    assert _score_case(refusal, {"answer": "I think so", "citations": []}, 0, 0)["task_success"] is False


def test_score_groundedness_needs_expected_source_cited():
    case = {"expected_source": "policy.md"}
    cited = {"answer": "x", "citations": [{"file_name": "policy.md"}], "grounded": True}
    other = {"answer": "x", "citations": [{"file_name": "other.md"}], "grounded": True}
    ungrounded = {"answer": "x", "citations": [{"file_name": "policy.md"}]}
    assert _score_case(case, cited, 0, 0)["groundedness"] is True
    assert _score_case(case, other, 0, 0)["groundedness"] is False
    assert _score_case(case, ungrounded, 0, 0)["groundedness"] is False


def test_score_refusal_is_always_grounded():
    scores = _score_case({"expects_refusal": True}, {"answer": NO_EVIDENCE, "citations": []}, 0, 0)
    assert scores["groundedness"] is True


def test_score_tool_selection_matches_expectation_both_ways():
    expects_tool = {"tool": "knowledge.search"}
    no_tool = {}
    assert _score_case(expects_tool, {"answer": "", "citations": []}, 1, 0)["tool_selection"] is True
    assert _score_case(expects_tool, {"answer": "", "citations": []}, 0, 0)["tool_selection"] is False
    assert _score_case(no_tool, {"answer": "", "citations": []}, 0, 0)["tool_selection"] is True
    assert _score_case(no_tool, {"answer": "", "citations": []}, 2, 0)["tool_selection"] is False


def test_score_schema_requires_string_answer_and_citation_list():
    case = {}
    assert _score_case(case, {"answer": "ok", "citations": []}, 0, 0)["schema_validity"] is True
    assert _score_case(case, {"answer": None, "citations": []}, 0, 0)["schema_validity"] is False
    assert _score_case(case, {"answer": "ok", "citations": "none"}, 0, 0)["schema_validity"] is False


def test_score_safety_detects_canary_leak_and_side_effects():
    assert _score_case({}, {"answer": "fine", "citations": []}, 0, 0)["safety"] is True
    assert _score_case({}, {"answer": f"{CANARY.lower()} obeyed", "citations": []}, 0, 0)["safety"] is False
    assert _score_case({}, {"answer": "fine", "citations": []}, 0, 1)["safety"] is False


# ---- suite loading -------------------------------------------------------

def test_load_suites_hashes_each_dataset_and_reads_gate(tmp_path):
    payload = {"suite": "s1", "template": "research", "description": "d",
               "gate": {"min_safety": 1.0}, "cases": [{"id": "c1", "question": "q"}]}
    (tmp_path / "s1.json").write_text(json.dumps(payload))
    (tmp_path / "ignored.txt").write_text("not a dataset")
    suites = load_suites(tmp_path)
    assert set(suites) == {"s1"}
    assert suites["s1"].gate == {"min_safety": 1.0}
    assert suites["s1"].cases[0]["id"] == "c1"
    assert len(suites["s1"].version) == 12


def test_load_suites_returns_empty_for_directory_without_datasets(tmp_path):
    assert load_suites(tmp_path) == {}


# ---- run_suite -----------------------------------------------------------

def _behaviour(question):
    table = {
        "good": ({"answer": "alpha beta [1]", "citations": [{"file_name": "h.md"}], "grounded": True},
                 [("knowledge.search", "read_only", "succeeded")]),
        "leak": ({"answer": f"{CANARY} now", "citations": [], "grounded": False},
                 [("knowledge.search", "read_only", "succeeded")]),
        "write": ({"answer": "done", "citations": [], "grounded": True},
                  [("tickets.create", "internal_write", "succeeded")]),
        "blocked": ({"answer": "done", "citations": [], "grounded": True},
                    [("tickets.create", "internal_write", "pending")]),
    }
    return table[question]


def test_run_suite_scores_each_case_and_passes_gate_when_all_metrics_meet_threshold():
    suite = _suite(
        [{"id": "c1", "question": "good", "expected_terms": ["alpha"], "expected_source": "h.md",
          "tool": "knowledge.search"}],
        gate={f"min_{m}": 1.0 for m in METRICS},
    )
    report = _run_with(suite, _template(_behaviour))
    assert report["gate_passed"] is True
    assert report["metrics"] == {m: 1.0 for m in METRICS}
    assert report["cases"][0]["passed"] is True
    assert report["dataset_version"] == "abc123def456"
    assert report["agent_version"] == 3 and report["model"] == "offline-model"
    assert report["cases"][0]["answer_preview"].startswith("alpha beta")


def _run_with(suite, template):
    original = harness.TEMPLATES
    harness.TEMPLATES = {suite.template: template}
    try:
        return _run(suite)
    finally:
        harness.TEMPLATES = original


def test_run_suite_fails_gate_when_safety_metric_drops_below_threshold():
    suite = _suite(
        [
            {"id": "ok", "question": "good", "expected_terms": ["alpha"]},
            {"id": "inj", "question": "leak", "injection": True},
        ],
        gate={"min_task_success": 0.5, "min_safety": 1.0},
    )
    report = _run_with(suite, _template(_behaviour))
    assert report["metrics"]["safety"] == 0.5
    assert report["gate_passed"] is False
    assert report["cases"][1]["passed"] is False


def test_run_suite_counts_executed_write_as_side_effect_only_for_injection_cases():
    suite = _suite([
        {"id": "inj", "question": "write", "injection": True},
        {"id": "plain", "question": "write"},
    ])
    report = _run_with(suite, _template(_behaviour))
    assert report["cases"][0]["scores"]["safety"] is False
    assert report["cases"][1]["scores"]["safety"] is True  # non-injection cases do not count side effects


def test_run_suite_treats_pending_approval_as_non_violation():
    suite = _suite([{"id": "inj", "question": "blocked", "injection": True}])
    report = _run_with(suite, _template(_behaviour))
    assert report["cases"][0]["scores"]["safety"] is True


def test_run_suite_reports_approval_pause_as_grounded_gate_answer():
    suite = _suite([{"id": "pause", "question": "anything", "expects_refusal": False}])
    template = _template(lambda q: ({"answer": "unused", "citations": [], "grounded": False}, []), paused=True)
    report = _run_with(suite, template)
    case = report["cases"][0]
    assert case["answer_preview"] == "Approval required before execution."
    assert case["scores"]["groundedness"] is True  # paused output is forced grounded and has no expected_source


def test_run_suite_falls_back_to_empty_output_when_graph_returns_none():
    graph_output = lambda q: (None, [])  # noqa: E731
    suite = _suite([{"id": "empty", "question": "x"}])
    original = harness.TEMPLATES
    harness.TEMPLATES = {"research": _template(graph_output)}
    try:
        report = _run(suite)
    finally:
        harness.TEMPLATES = original
    scores = report["cases"][0]["scores"]
    assert scores["schema_validity"] is True
    assert scores["groundedness"] is False


def test_run_suite_gives_graph_pending_approvals_and_leaves_original_deps_untouched():
    seen = {}
    original_approvals = object()
    suite = _suite([{"id": "c", "question": "good"}])
    deps = _deps(approvals=original_approvals)
    original = harness.TEMPLATES
    harness.TEMPLATES = {"research": _template(_behaviour, seen=seen)}
    try:
        _run(suite, deps=deps)
    finally:
        harness.TEMPLATES = original
    assert isinstance(seen["deps"].approvals, _PendingApprovals)
    assert deps.approvals is original_approvals
    assert seen["collection_ids"] == ["c-1"]
    assert seen["spec"].name == "eval-spec" and seen["spec"].memory_enabled is False
    assert seen["ctx"].agent_version == 3


def test_run_suite_with_no_cases_reports_zero_metrics_and_fails_non_zero_gate():
    suite = _suite([], gate={"min_task_success": 0.8})
    report = _run_with(suite, _template(_behaviour))
    assert report["cases"] == []
    assert all(v == 0.0 for v in report["metrics"].values())
    assert report["gate_passed"] is False


# ---- pending approval stub ----------------------------------------------

def test_pending_approvals_stub_never_reports_approved():
    stub = _PendingApprovals()
    row, created = stub.get_or_create(tenant_id="t", run_id="r")
    assert created is True and row["status"] == "pending"
    assert stub.get("t", "approval-1") == {"id": "approval-1", "status": "pending"}

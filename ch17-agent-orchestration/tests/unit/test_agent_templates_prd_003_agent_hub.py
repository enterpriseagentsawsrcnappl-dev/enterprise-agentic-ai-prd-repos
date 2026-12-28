"""Unit tests for the LangGraph agent templates (research, knowledge) and the registry.

Graphs are compiled with an in-memory checkpointer and run with fake gateway, LLM and memory.
"""

from __future__ import annotations

import pytest
from langgraph.checkpoint.memory import MemorySaver

from agentic.agent_sdk.contracts import RunCancelled
from agentic.agents import knowledge_assistant, registry, research_agent
from agentic.agents.registry import (
    FRAMEWORK_SUPPORT,
    TEMPLATE_TOOLS,
    TEMPLATES,
    default_configuration,
    supports,
)
from agentic.llm.offline import NO_EVIDENCE
from tests.unit.support_prd_003_agent_hub import (
    FakeGateway,
    FakeLLM,
    FakeMemory,
    make_ctx,
    make_deps,
    make_hit,
    make_spec,
)

LEAVE_HIT = make_hit("c1", "Sixteen weeks of paid parental leave are provided.", score=0.9,
                     citation="policy.pdf#c1", file_name="policy.pdf", page=2)


def _gateway_returning(hits):
    return FakeGateway(responses={"knowledge.search": {"hits": hits}})


def _run(module, deps, ctx, question, collections=("col-1",), spec=None, thread="run-1"):
    spec = spec or make_spec(template=module.TEMPLATE)
    graph = module.build_graph(ctx, deps, spec, list(collections), MemorySaver())
    config = {"configurable": {"thread_id": thread}}
    graph.invoke({"question": question, "message": question}, config)
    return dict(graph.get_state(config).values)


# ---- research template ------------------------------------------------------

def test_split_subquestions_splits_on_question_marks_and_conjunctions():
    parts = research_agent.split_subquestions(
        "What is the data residency policy and what is the availability objective?")
    assert 1 <= len(parts) <= 3
    assert all(len(p) > 12 for p in parts)


def test_split_subquestions_respects_limit_and_fallback():
    many = "first long question part one?; second long question part two?; third long question part three?; fourth long question part four?"
    assert len(research_agent.split_subquestions(many)) == 3
    assert len(research_agent.split_subquestions(many, limit=2)) == 2
    assert research_agent.split_subquestions("  hi  ") == ["hi"]


def test_research_graph_happy_path_produces_grounded_output_and_memory():
    ctx, events = make_ctx()
    memory = FakeMemory()
    gateway = _gateway_returning([LEAVE_HIT])
    llm = FakeLLM(reply="Parental leave is sixteen weeks [1].")
    deps = make_deps(gateway=gateway, llm=llm, memory=memory)

    state = _run(research_agent, deps, ctx,
                 "How many weeks of parental leave are provided and what is the approval rule?")

    out = state["output"]
    assert out["answer"] == "Parental leave is sixteen weeks [1]."
    assert out["grounded"] is True
    assert out["notes"] == []
    assert out["citations"] == [{"n": 1, "file_name": "policy.pdf", "page": 2, "chunk_id": "c1",
                                 "citation": "policy.pdf#c1"}]
    assert out["sources_consulted"] == 1
    assert len(out["subquestions"]) >= 1
    # Every knowledge call goes through the tool gateway with the collection id.
    assert all(tool == "knowledge.search" and args["collection_id"] == "col-1" for tool, args in gateway.calls)
    # Episodic memory written because the answer is grounded.
    assert memory.written and memory.written[0]["memory_type"] == "episodic"
    steps = [d.get("step") for t, d in events if t == "agent.step"]
    assert steps == ["plan", "verify", "memory.write"]


def test_research_graph_no_evidence_reports_honest_refusal_without_llm_call():
    ctx, _ = make_ctx()
    memory = FakeMemory()
    llm = FakeLLM()
    deps = make_deps(gateway=_gateway_returning([]), llm=llm, memory=memory)
    out = _run(research_agent, deps, ctx, "What is the travel policy for interns this year?")["output"]
    assert out["answer"] == NO_EVIDENCE
    # The "no evidence" refusal is accepted by the grounding check (it cites nothing by design).
    assert out["grounded"] is True
    assert out["sources_consulted"] == 0
    assert out["citations"] == []
    assert llm.calls == []


def test_research_graph_cancel_before_plan_raises_run_cancelled():
    ctx, _ = make_ctx(is_cancelled=lambda: True)
    deps = make_deps(gateway=_gateway_returning([LEAVE_HIT]))
    with pytest.raises(RunCancelled):
        _run(research_agent, deps, ctx, "How many weeks of parental leave are provided today?")


def test_research_graph_ungrounded_answer_is_reported_in_notes():
    ctx, _ = make_ctx()
    deps = make_deps(gateway=_gateway_returning([LEAVE_HIT]),
                     llm=FakeLLM(reply="Unrelated rockets claim [1]."), memory=FakeMemory())
    out = _run(research_agent, deps, ctx, "How many weeks of parental leave are provided today?")["output"]
    assert out["grounded"] is False
    assert out["notes"] and "term overlap" in out["notes"][0]


# ---- knowledge template -----------------------------------------------------

def test_knowledge_graph_happy_path_writes_output_and_memory():
    ctx, events = make_ctx()
    memory = FakeMemory()
    deps = make_deps(gateway=_gateway_returning([LEAVE_HIT]),
                     llm=FakeLLM(reply="Sixteen weeks of paid parental leave [1]."), memory=memory)
    out = _run(knowledge_assistant, deps, ctx, "How many weeks of paid parental leave?")["output"]
    assert out["grounded"] is True
    assert out["memory_used"] == 0
    assert out["citations"][0]["n"] == 1
    assert out["notes"] == []
    assert memory.written and memory.written[0]["content"]["question"].startswith("How many")
    assert [d["step"] for t, d in events if t == "agent.step"] == ["verify", "memory.write"]


def test_knowledge_graph_counts_recalled_memories_and_skips_memory_write_when_ungrounded():
    ctx, _ = make_ctx()
    memory = FakeMemory(records=[{"id": "x", "memory_type": "episodic", "provenance": {}, "content": {}}])
    deps = make_deps(gateway=_gateway_returning([]), llm=FakeLLM(), memory=memory)
    out = _run(knowledge_assistant, deps, ctx, "What is the approved laptop model for engineers?")["output"]
    assert out["memory_used"] == 1
    assert out["answer"] == NO_EVIDENCE
    assert out["grounded"] is True
    assert out["citations"] == []


def test_knowledge_graph_ungrounded_answer_skips_memory_write():
    ctx, _ = make_ctx()
    memory = FakeMemory()
    deps = make_deps(gateway=_gateway_returning([LEAVE_HIT]),
                     llm=FakeLLM(reply="Rockets orbit the moon [1]."), memory=memory)
    out = _run(knowledge_assistant, deps, ctx, "How many weeks of parental leave?")["output"]
    assert out["grounded"] is False
    assert memory.written == []


def test_knowledge_graph_cancel_raises():
    ctx, _ = make_ctx(is_cancelled=lambda: True)
    with pytest.raises(RunCancelled):
        _run(knowledge_assistant, make_deps(gateway=_gateway_returning([LEAVE_HIT])), ctx, "parental leave weeks?")


# ---- registry ---------------------------------------------------------------

def test_registry_loads_builtin_templates():
    assert TEMPLATES["research"] is research_agent
    assert TEMPLATES["knowledge"] is knowledge_assistant


def test_register_template_adds_a_host_supplied_template(monkeypatch):
    from types import ModuleType

    monkeypatch.setattr(registry, "TEMPLATES", dict(registry.TEMPLATES))
    fake = ModuleType("fake_workflow")
    fake.TEMPLATE = "workflow"
    registry.register_template(fake)
    assert registry.TEMPLATES["workflow"] is fake
    assert set(registry.TEMPLATES) == {"research", "knowledge", "workflow"}


def test_default_configuration_copies_template_defaults():
    cfg = default_configuration("research")
    assert cfg["system_prompt"] == research_agent.DEFAULT_SYSTEM_PROMPT
    assert cfg["tools"] == ["knowledge.search"]
    assert cfg["max_steps"] == 8 and cfg["token_budget"] == 20000
    assert cfg["memory_enabled"] is True and cfg["knowledge_collection_ids"] == []
    # Returned tool list is a copy, not the shared registry list.
    cfg["tools"].append("x")
    assert TEMPLATE_TOOLS["research"] == ["knowledge.search"]


def test_supports_matrix():
    assert supports("langgraph", "workflow") is True
    assert supports("strands", "research") is False
    assert supports("unknown-framework", "knowledge") is False
    assert FRAMEWORK_SUPPORT["strands"] == frozenset({"knowledge"})

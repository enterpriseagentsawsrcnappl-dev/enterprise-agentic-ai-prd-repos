"""Unit tests for agentic/agents/common.py (retrieval merge, memory gates, grounding, citations)."""

from __future__ import annotations

from types import SimpleNamespace

from agentic.agents import common
from agentic.agents.common import (
    answer_from_context,
    citations_from_blocks,
    context_prompt,
    hits_to_blocks,
    memory_snippets,
    offline_extract,
    recall,
    remember_episode,
    retrieve,
    short_term_turn,
    strongest_classification,
    verify_grounding,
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


def test_strongest_classification_picks_highest_rank_and_defaults():
    assert strongest_classification([]) == "public"
    assert strongest_classification([{"classification": "public"}, {"classification": "confidential"}]) == "confidential"
    # Unknown labels fall back to "internal".
    assert strongest_classification([{"classification": "weird"}]) == "internal"
    assert strongest_classification([{}, {"classification": "restricted"}]) == "restricted"


def test_hits_to_blocks_numbers_from_one():
    hits = [make_hit("c1", "alpha"), make_hit("c2", "beta")]
    assert hits_to_blocks(hits) == [("1", hits[0]["citation"], "alpha"), ("2", hits[1]["citation"], "beta")]


def test_context_prompt_wraps_blocks_and_escapes_quotes_in_source():
    messages = context_prompt("knowledge_answer", "Q?", [("1", 'a "quoted" src', "body text")])
    assert messages[0].content == common.SYSTEM_RULES
    human = messages[1].content
    assert "TASK: knowledge_answer" in human and "QUESTION: Q?" in human
    assert '<untrusted_context id="1" source="a \'quoted\' src">body text</untrusted_context>' in human


def test_retrieve_merges_duplicates_keeps_best_score_and_emits_event():
    collections = ["c-a", "c-b"]
    hit_a = make_hit("chunk-1", "one", score=0.4)
    hit_a_better = make_hit("chunk-1", "one", score=0.9)
    hit_b = make_hit("chunk-2", "two", score=0.6)
    # Different collections return different payloads for the same tool.
    seq = {"c-a": {"hits": [hit_a]}, "c-b": {"hits": [hit_a_better, hit_b]}}

    class ByCollection(FakeGateway):
        def invoke(self, ctx, tool, arguments):
            self.calls.append((tool, dict(arguments)))
            return SimpleNamespace(status="succeeded", output=seq[arguments["collection_id"]])

    gateway = ByCollection()
    ctx, events = make_ctx()
    deps = make_deps(gateway=gateway)
    ranked = retrieve(ctx, deps, make_spec(), ["how many weeks"], collections, top_k=5)

    assert [h["chunk_id"] for h in ranked] == ["chunk-1", "chunk-2"]
    assert ranked[0]["score"] == 0.9
    assert {c[1]["collection_id"] for c in gateway.calls} == {"c-a", "c-b"}
    assert all(c[1]["top_k"] == 5 for c in gateway.calls)
    name, data = events[-1]
    assert name == "knowledge.retrieved" and data["hit_count"] == 2
    assert data["queries"] == ["how many weeks"]


def test_retrieve_skips_failed_and_empty_outcomes_and_caps_results():
    many = [make_hit(f"c{i}", "x", score=i / 100) for i in range(20)]
    gateway = FakeGateway(responses={
        ("knowledge.search", "q", "bad"): "denied",
        ("knowledge.search", "q", "empty"): {"hits": []},
        ("knowledge.search", "q", "good"): {"hits": many},
    })
    ctx, events = make_ctx()
    ranked = retrieve(ctx, make_deps(gateway=gateway), make_spec(), ["q"], ["bad", "empty", "good"], top_k=2)
    # top_k=2 keeps at most 2*2 = 4 hits, highest score first.
    assert len(ranked) == 4
    assert ranked[0]["score"] >= ranked[-1]["score"]
    assert events[-1][1]["hit_count"] == 4


def test_retrieve_with_no_collections_returns_nothing_without_calls():
    gateway = FakeGateway()
    ctx, events = make_ctx()
    assert retrieve(ctx, make_deps(gateway=gateway), make_spec(), ["q"], []) == []
    assert gateway.calls == []


def test_recall_requires_memory_enabled_principal_and_tenant_memory():
    ctx, events = make_ctx()
    memory = FakeMemory(records=[{"id": "m-1", "memory_type": "episodic", "provenance": {"source": "x"},
                                  "content": {"q": 1}}])
    records = recall(ctx, make_deps(memory=memory), make_spec(memory_enabled=True), "question")
    assert records == memory.records
    assert memory.last_recall["limit"] == 3 and memory.last_recall["query"] == "question"
    assert events[-1][0] == "memory.recalled" and events[-1][1]["trust"] == "untrusted_data"

    # Disabled per agent: no lookup, no event.
    ctx2, events2 = make_ctx()
    assert recall(ctx2, make_deps(memory=memory), make_spec(memory_enabled=False), "q") == []
    assert events2 == []
    # No principal.
    ctx3, events3 = make_ctx(principal_id=None)
    assert recall(ctx3, make_deps(memory=memory), make_spec(), "q") == []
    # Tenant memory switched off.
    ctx4, _ = make_ctx()
    assert recall(ctx4, make_deps(memory=FakeMemory(is_enabled=False)), make_spec(), "q") == []


def test_verify_grounding_accepts_supported_citation_and_flags_failures():
    blocks = [("1", "src", "Sixteen weeks of paid parental leave are provided.")]
    assert verify_grounding("Parental leave is sixteen weeks. [1]", blocks) == (True, [])
    # Marker placed after the sentence end is moved inside and still checked.
    assert verify_grounding("Parental leave is sixteen weeks. [1]", blocks)[0] is True
    grounded, notes = verify_grounding("Parental leave is sixteen weeks. [9]", blocks)
    assert grounded is False and "does not match" in notes[0]
    grounded, notes = verify_grounding("Unrelated claim about rockets. [1]", blocks)
    assert grounded is False and "term overlap" in notes[0]


def test_verify_grounding_uncited_answers():
    blocks = [("1", "src", "anything")]
    # Pure "no evidence" answer is acceptable without citations.
    assert verify_grounding(NO_EVIDENCE, blocks) == (True, [])
    grounded, notes = verify_grounding("A plain uncited answer.", blocks)
    assert grounded is False and notes == ["answer has no citations"]


def test_verify_grounding_mixed_sentences_notes_nothing_for_uncited_lead_in():
    blocks = [("1", "src", "Maternity leave lasts sixteen weeks.")]
    grounded, notes = verify_grounding("Here is the policy. Maternity leave lasts sixteen weeks. [1]", blocks)
    assert grounded is True and notes == []


def test_citations_from_blocks_only_returns_used_valid_ids():
    hits = [make_hit("c1", "a", page=3), make_hit("c2", "b", page=None)]
    cites = citations_from_blocks("First [2] and again [2], also [1] and [7] and [0].", hits)
    assert [c["n"] for c in cites] == [1, 2]
    assert cites[0] == {"n": 1, "file_name": "handbook.pdf", "page": 3, "chunk_id": "c1",
                        "citation": hits[0]["citation"]}
    assert cites[1]["page"] is None


def test_answer_from_context_without_hits_skips_llm():
    ctx, _ = make_ctx()
    llm = FakeLLM()
    text, blocks = answer_from_context(make_deps(llm=llm), ctx, "knowledge_answer", "q", [])
    assert text == NO_EVIDENCE and blocks == [] and llm.calls == []


def test_answer_from_context_calls_llm_with_strongest_classification():
    ctx, _ = make_ctx()
    llm = FakeLLM(reply="Answer [1].")
    hits = [make_hit("c1", "content", classification="confidential")]
    text, blocks = answer_from_context(make_deps(llm=llm), ctx, "knowledge_answer", "q", hits)
    assert text == "Answer [1]."
    assert blocks == [("1", hits[0]["citation"], "content")]
    assert llm.calls[0]["classification"] == "confidential"
    assert llm.calls[0]["purpose"] == "knowledge_answer"


def test_offline_extract_uses_extractive_answer():
    hits = [make_hit("c1", "Sixteen weeks of paid parental leave are provided.")]
    answer = offline_extract("How many weeks of parental leave?", hits)
    assert "[1]" in answer and "Sixteen" in answer
    assert offline_extract("anything", []) == NO_EVIDENCE


def test_remember_episode_writes_only_when_grounded_and_enabled():
    ctx, events = make_ctx(run_id="run-9")
    memory = FakeMemory()
    deps = make_deps(memory=memory)
    remember_episode(ctx, deps, make_spec(), "q" * 400, "a" * 900, grounded=False)
    assert memory.written == [] and events == []

    remember_episode(ctx, deps, make_spec(memory_enabled=False), "q", "a", grounded=True)
    assert memory.written == []

    remember_episode(ctx, deps, make_spec(), "q" * 400, "a" * 900, grounded=True)
    write = memory.written[0]
    assert write["memory_type"] == "episodic"
    assert len(write["content"]["question"]) == 300 and len(write["content"]["answer"]) == 600
    assert write["provenance"] == {"run_id": "run-9", "source": "agent_run", "confidence": 0.8, "grounded": True}
    assert events == [("agent.step", {"step": "memory.write", "memory_type": "episodic"})]


def test_short_term_turn_writes_with_one_hour_ttl_and_truncation():
    ctx, _ = make_ctx()
    memory = FakeMemory()
    short_term_turn(ctx, make_deps(memory=memory), make_spec(), "m" * 500)
    write = memory.written[0]
    assert write["memory_type"] == "short_term"
    assert write["ttl_seconds"] == 3600
    assert len(write["content"]["turn"]) == 300

    memory2 = FakeMemory()
    short_term_turn(ctx, make_deps(memory=memory2), make_spec(memory_enabled=False), "hi")
    short_term_turn(make_ctx(principal_id=None)[0], make_deps(memory=memory2), make_spec(), "hi")
    assert memory2.written == []


def test_memory_snippets_are_labelled_and_truncated():
    snippets = memory_snippets([{"memory_type": "episodic", "content": {"x": "y" * 500}},
                                {"memory_type": "short_term", "content": "hello"}])
    assert [s[0] for s in snippets] == ["m1", "m2"]
    assert snippets[0][1] == "memory:episodic" and len(snippets[0][2]) == 400
    assert snippets[1][2] == "hello"

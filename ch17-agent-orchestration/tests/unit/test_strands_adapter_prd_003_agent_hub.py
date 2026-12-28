"""Unit tests for agentic/runtime/strands_adapter.py using the offline Strands model (no network)."""

from __future__ import annotations

import asyncio
import json

import pytest

from agentic.agent_sdk.contracts import RunCancelled
from agentic.core.config import Settings
from agentic.llm.offline import NO_EVIDENCE
from agentic.runtime import strands_adapter as adapter
from agentic.runtime.strands_adapter import (
    OFFLINE_MODEL_ID,
    OfflineStrandsModel,
    _latest_tool_result,
    _model_for,
    run_knowledge_with_strands,
)
from tests.unit.support_prd_003_agent_hub import FakeGateway, FakeMemory, make_ctx, make_deps, make_hit, make_spec

LEAVE_HIT = make_hit("c1", "Sixteen weeks of paid parental leave are provided.", score=0.9,
                     citation="policy.pdf#c1", file_name="policy.pdf", page=1)


def _collect(model, messages):
    async def run():
        return [event async for event in model.stream(messages)]

    return asyncio.run(run())


def _tool_result_message(payload):
    return {"role": "user", "content": [{"toolResult": {"toolUseId": "tu", "content": [payload]}}]}


def test_offline_model_config_and_setters():
    model = OfflineStrandsModel("col-1", "q")
    assert model.get_config() == {"model_id": OFFLINE_MODEL_ID}
    assert model.update_config(temperature=0) is None


def test_offline_model_first_turn_requests_knowledge_search_tool():
    events = _collect(OfflineStrandsModel("col-1", "How many weeks?"), [])
    start = events[1]["contentBlockStart"]["start"]["toolUse"]
    assert start["name"] == "knowledge_search"
    tool_input = json.loads(events[2]["contentBlockDelta"]["delta"]["toolUse"]["input"])
    assert tool_input == {"query": "How many weeks?", "collection_id": "col-1", "top_k": 5}
    assert events[3] == {"contentBlockStop": {}}
    assert events[4] == {"messageStop": {"stopReason": "tool_use"}}


def test_offline_model_second_turn_answers_from_tool_result_with_citations():
    payload = {"hits": [{"content": "Sixteen weeks of paid parental leave are provided.",
                         "citation": "policy.pdf#c1", "classification": "internal", "file_name": "policy.pdf",
                         "page": 1, "chunk_id": "c1", "score": 0.9}]}
    events = _collect(OfflineStrandsModel("col-1", "How many weeks of paid parental leave?"),
                      [_tool_result_message({"json": payload})])
    text = events[2]["contentBlockDelta"]["delta"]["text"]
    assert "[1]" in text and "Sixteen" in text
    assert events[4] == {"messageStop": {"stopReason": "end_turn"}}


def test_offline_model_without_hits_says_no_evidence():
    events = _collect(OfflineStrandsModel("col-1", "q"), [_tool_result_message({"json": {"hits": []}})])
    assert events[2]["contentBlockDelta"]["delta"]["text"] == NO_EVIDENCE


def test_offline_model_always_ends_with_usage_metadata():
    events = _collect(OfflineStrandsModel("col-1", "q"), [])
    assert events[-1]["metadata"]["usage"]["totalTokens"] == 0


def test_structured_output_is_not_supported():
    model = OfflineStrandsModel("col-1", "q")

    async def run():
        async for _ in model.structured_output(None):
            pass

    with pytest.raises(NotImplementedError):
        asyncio.run(run())


def test_latest_tool_result_prefers_json_then_text_and_ignores_other_blocks():
    assert json.loads(_latest_tool_result(
        [_tool_result_message({"json": {"hits": [1]}})]))["hits"] == [1]
    assert _latest_tool_result([_tool_result_message({"text": "plain"})]) == "plain"
    assert _latest_tool_result([{"role": "user", "content": [{"text": "hi"}]}]) is None
    assert _latest_tool_result([]) is None


def test_model_for_uses_offline_unless_azure_is_fully_configured():
    offline = _model_for(Settings(database_url="x"), "col-1", "q")
    assert isinstance(offline, OfflineStrandsModel)
    # azure selected but no key: falls back to offline.
    partial = Settings(database_url="x", llm_provider="azure_openai", azure_openai_endpoint="https://e.example")
    assert isinstance(_model_for(partial, "col-1", "q"), OfflineStrandsModel)


def test_model_for_builds_azure_openai_model_without_network():
    from pydantic import SecretStr
    from strands.models.openai import OpenAIModel

    settings = Settings(database_url="x", llm_provider="azure_openai",
                        azure_openai_endpoint="https://example.openai.azure.com",
                        azure_openai_api_key=SecretStr("not-a-real-key"))
    model = _model_for(settings, "col-1", "q")
    assert isinstance(model, OpenAIModel)
    assert model.get_config()["model_id"] == settings.azure_openai_chat_deployment


def test_run_with_strands_grounded_answer_end_to_end():
    ctx, events = make_ctx()
    memory = FakeMemory()
    gateway = FakeGateway(responses={"knowledge.search": {"hits": [LEAVE_HIT]}})
    deps = make_deps(gateway=gateway, memory=memory)
    spec = make_spec(framework="strands", template="knowledge", system_prompt="be brief")
    out = run_knowledge_with_strands(settings=Settings(database_url="x"), ctx=ctx, deps=deps, spec=spec,
                                     question="How many weeks of paid parental leave are provided?",
                                     collection_id="col-1")
    assert out["framework"] == "strands"
    assert "Sixteen weeks" in out["answer"] and "[1]" in out["answer"]
    assert out["grounded"] is True
    assert out["citations"][0]["file_name"] == "policy.pdf"
    assert gateway.calls[0] == ("knowledge.search", {"collection_id": "col-1",
                                                     "query": "How many weeks of paid parental leave are provided?",
                                                     "top_k": 5})
    assert ctx.usage.model_calls == 1
    assert memory.written and memory.written[0]["provenance"]["grounded"] is True
    step = [d for t, d in events if t == "agent.step"][0]
    assert step["model"] == OFFLINE_MODEL_ID


def test_run_with_strands_without_evidence_is_ungrounded_and_writes_no_memory():
    ctx, _ = make_ctx()
    memory = FakeMemory()
    gateway = FakeGateway(responses={"knowledge.search": {"hits": []}})
    deps = make_deps(gateway=gateway, memory=memory)
    out = run_knowledge_with_strands(settings=Settings(database_url="x"), ctx=ctx, deps=deps,
                                     spec=make_spec(framework="strands", template="knowledge"),
                                     question="What is the laptop policy?", collection_id="col-1")
    assert out["grounded"] is False and out["notes"] == ["no evidence retrieved"]
    assert out["citations"] == []
    assert memory.written == []


def test_run_with_strands_tool_failure_returns_empty_hits(monkeypatch):
    ctx, _ = make_ctx()
    gateway = FakeGateway(responses={"knowledge.search": "denied"})
    out = run_knowledge_with_strands(settings=Settings(database_url="x"), ctx=ctx,
                                     deps=make_deps(gateway=gateway, memory=FakeMemory()),
                                     spec=make_spec(framework="strands", template="knowledge"),
                                     question="anything at all?", collection_id="col-1")
    assert out["grounded"] is False and out["citations"] == []


def test_run_with_strands_honours_cancellation_before_invoking_model():
    ctx, _ = make_ctx(is_cancelled=lambda: True)
    with pytest.raises(RunCancelled):
        run_knowledge_with_strands(settings=Settings(database_url="x"), ctx=ctx,
                                   deps=make_deps(gateway=FakeGateway(), memory=FakeMemory()),
                                   spec=make_spec(framework="strands", template="knowledge"),
                                   question="q?", collection_id="col-1")

"""Strands Agents adapter (PRD-002, ADR-002).

The adapter maps AgentSpec and RunContext onto a strands.Agent. Tools are thin wrappers
that call the ToolGateway, so Strands never talks to a tool, the network or the model
provider directly. Public API payloads contain only the framework-neutral output shape.

Model selection:
  * llm_provider=azure_openai -> strands OpenAIModel bound to an Azure OpenAI client.
  * otherwise -> OfflineStrandsModel, a deterministic model that emits the same
    Converse-format stream events a real provider would: one tool call, then a cited answer.

Parity (ADR-002): this release supports the read-only `knowledge` template under Strands.
Side-effecting workflows require LangGraph, whose interrupt/resume gate is the tested
approval path. The API rejects framework=strands with template=workflow.
"""

from __future__ import annotations

import json
from typing import Any, AsyncIterable

from strands import Agent, tool
from strands.models.model import Model

from agentic.agent_sdk.contracts import AgentSpec, RunContext
from agentic.core.config import Settings
from agentic.agents.common import AgentDeps, citations_from_blocks, hits_to_blocks, remember_episode, verify_grounding
from agentic.llm.offline import NO_EVIDENCE, extract_answer

OFFLINE_MODEL_ID = "offline-strands-extractive-v1"


class OfflineStrandsModel(Model):
    """Deterministic Converse-format model used when no cloud provider is configured."""

    def __init__(self, collection_id: str, question: str) -> None:
        self._collection_id = collection_id
        self._question = question

    def get_config(self) -> dict[str, Any]:
        return {"model_id": OFFLINE_MODEL_ID}

    def update_config(self, **model_config: Any) -> None:
        return None

    async def stream(self, messages: Any, tool_specs: Any = None, system_prompt: Any = None, **kwargs: Any) -> AsyncIterable[Any]:
        result_text = _latest_tool_result(messages)
        if result_text is None:
            yield {"messageStart": {"role": "assistant"}}
            yield {"contentBlockStart": {"start": {"toolUse": {"toolUseId": "tu-search-1", "name": "knowledge_search"}}}}
            yield {"contentBlockDelta": {"delta": {"toolUse": {"input": json.dumps({
                "query": self._question, "collection_id": self._collection_id, "top_k": 5})}}}}
            yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "tool_use"}}
        else:
            hits = json.loads(result_text).get("hits", [])
            answer = extract_answer(self._question, hits_to_blocks(hits))[0] if hits else NO_EVIDENCE
            yield {"messageStart": {"role": "assistant"}}
            yield {"contentBlockStart": {"start": {}}}
            yield {"contentBlockDelta": {"delta": {"text": answer}}}
            yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "end_turn"}}
        yield {"metadata": {"usage": {"inputTokens": 0, "outputTokens": 0, "totalTokens": 0},
                            "metrics": {"latencyMs": 0}}}

    async def structured_output(self, *args: Any, **kwargs: Any) -> AsyncIterable[Any]:  # pragma: no cover
        raise NotImplementedError("structured output is not used by the knowledge template")
        yield  # noqa: unreachable - marks this as an async generator


def _latest_tool_result(messages: Any) -> str | None:
    for message in reversed(list(messages)):
        for block in message.get("content", []):
            if "toolResult" in block:
                for part in block["toolResult"].get("content", []):
                    if "json" in part:
                        return json.dumps(part["json"])
                    if "text" in part:
                        return part["text"]
    return None


def _model_for(settings: Settings, collection_id: str, question: str) -> Model:
    if settings.llm_provider == "azure_openai" and settings.azure_openai_endpoint and settings.azure_openai_api_key:
        from openai import AzureOpenAI
        from strands.models.openai import OpenAIModel

        client = AzureOpenAI(
            azure_endpoint=settings.azure_openai_endpoint,
            api_key=settings.azure_openai_api_key.get_secret_value(),
            api_version=settings.azure_openai_api_version,
        )
        return OpenAIModel(client=client, model_id=settings.azure_openai_chat_deployment, params={"temperature": 0})
    return OfflineStrandsModel(collection_id, question)


def run_knowledge_with_strands(
    *,
    settings: Settings,
    ctx: RunContext,
    deps: AgentDeps,
    spec: AgentSpec,
    question: str,
    collection_id: str,
) -> dict[str, Any]:
    collected: list[dict[str, Any]] = []

    @tool(name="knowledge_search", description="Search approved enterprise knowledge; returns cited chunks.")
    def knowledge_search(query: str, collection_id: str, top_k: int = 5) -> dict[str, Any]:
        outcome = deps.gateway.invoke(ctx, "knowledge.search",
                                      {"collection_id": collection_id, "query": query, "top_k": top_k})
        if outcome.status != "succeeded" or not outcome.output:
            return {"hits": []}
        collected.extend(outcome.output["hits"])
        return outcome.output

    model = _model_for(settings, collection_id, question)
    agent = Agent(model=model, tools=[knowledge_search], system_prompt=spec.system_prompt,
                  callback_handler=None, name=spec.name)
    ctx.check_cancel()
    ctx.check_budget()
    ctx.event("agent.step", {"step": "strands.agent.invoke", "framework": "strands",
                             "model": model.get_config().get("model_id")})
    response = agent(question)
    ctx.usage.model_calls += 1
    answer = str(response).strip() or NO_EVIDENCE
    hits = collected[:8]
    blocks = hits_to_blocks(hits)
    grounded, notes = verify_grounding(answer, blocks) if hits else (False, ["no evidence retrieved"])
    citations = citations_from_blocks(answer, hits)
    remember_episode(ctx, deps, spec, question, answer, grounded)
    return {
        "answer": answer,
        "citations": citations,
        "grounded": grounded,
        "framework": "strands",
        "notes": notes,
    }


"""Enterprise knowledge assistant (PRD-018 reference app 3), implemented as a LangGraph StateGraph.

Flow: recall (memory, ACL-filtered) -> retrieve (hybrid RRF search) -> answer (LangChain
chat model, cited) -> verify (grounding) -> remember (episodic memory, only when grounded).
This template also runs under the Strands adapter (see backend/agent_sdk/strands_adapter.py),
which is the parity case documented in ADR-002.
"""

from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from agentic.agent_sdk.contracts import AgentSpec, RunContext
from agentic.agents.common import (
    AgentDeps,
    answer_from_context,
    citations_from_blocks,
    recall,
    remember_episode,
    retrieve,
    verify_grounding,
)

TEMPLATE = "knowledge"


class KnowledgeState(TypedDict, total=False):
    question: str
    memories: list[dict[str, Any]]
    hits: list[dict[str, Any]]
    answer: str
    citations: list[dict[str, Any]]
    grounded: bool
    notes: list[str]
    output: dict[str, Any]


def build_graph(ctx: RunContext, deps: AgentDeps, spec: AgentSpec, collection_ids: list[str], checkpointer: Any):
    def recall_node(state: KnowledgeState) -> dict[str, Any]:
        ctx.check_cancel()
        return {"memories": recall(ctx, deps, spec, state["question"])}

    def retrieve_node(state: KnowledgeState) -> dict[str, Any]:
        ctx.check_cancel()
        return {"hits": retrieve(ctx, deps, spec, [state["question"]], collection_ids, top_k=5)}

    def answer(state: KnowledgeState) -> dict[str, Any]:
        ctx.check_cancel()
        text, _blocks = answer_from_context(deps, ctx, "knowledge_answer", state["question"], state.get("hits", []))
        return {"answer": text, "citations": citations_from_blocks(text, state.get("hits", []))}

    def verify(state: KnowledgeState) -> dict[str, Any]:
        blocks = [(str(i + 1), h["citation"], h["content"]) for i, h in enumerate(state.get("hits", []))]
        grounded, notes = verify_grounding(state["answer"], blocks)
        ctx.event("agent.step", {"step": "verify", "grounded": grounded})
        return {"grounded": grounded, "notes": notes}

    def remember(state: KnowledgeState) -> dict[str, Any]:
        remember_episode(ctx, deps, spec, state["question"], state["answer"], state.get("grounded", False))
        return {"output": {
            "answer": state["answer"],
            "citations": state.get("citations", []),
            "grounded": state.get("grounded", False),
            "memory_used": len(state.get("memories", [])),
            "notes": state.get("notes", []),
        }}

    graph = StateGraph(KnowledgeState)
    for name, fn in [("recall", recall_node), ("retrieve", retrieve_node), ("answer", answer),
                     ("verify", verify), ("remember", remember)]:
        graph.add_node(name, fn)
    graph.add_edge(START, "recall")
    graph.add_edge("recall", "retrieve")
    graph.add_edge("retrieve", "answer")
    graph.add_edge("answer", "verify")
    graph.add_edge("verify", "remember")
    graph.add_edge("remember", END)
    return graph.compile(checkpointer=checkpointer)


DEFAULT_SYSTEM_PROMPT = (
    "Answer employee questions from approved enterprise knowledge. Cite sources. "
    "Never reveal content above the caller's clearance."
)

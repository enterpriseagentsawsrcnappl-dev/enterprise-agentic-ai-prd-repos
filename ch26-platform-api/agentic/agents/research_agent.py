"""Research assistant (PRD-018 reference app 1), implemented as a LangGraph StateGraph.

Flow: plan -> recall -> research (parallel knowledge.search per sub-question) ->
synthesize (LangChain chat model) -> verify (grounding check) -> remember (episodic memory).
Every knowledge call goes through the ToolGateway, so tenant, clearance, policy and audit apply.
"""

from __future__ import annotations

import re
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

TEMPLATE = "research"


class ResearchState(TypedDict, total=False):
    question: str
    subquestions: list[str]
    memories: list[dict[str, Any]]
    hits: list[dict[str, Any]]
    answer: str
    citations: list[dict[str, Any]]
    grounded: bool
    notes: list[str]
    output: dict[str, Any]


def split_subquestions(question: str, limit: int = 3) -> list[str]:
    parts = re.split(r"\?|;|\n| and | as well as ", question)
    cleaned = [p.strip(" .,") for p in parts if len(p.strip(" .,")) > 12]
    return (cleaned[:limit] or [question.strip()])


def build_graph(ctx: RunContext, deps: AgentDeps, spec: AgentSpec, collection_ids: list[str], checkpointer: Any):
    def plan(state: ResearchState) -> dict[str, Any]:
        ctx.check_cancel()
        subs = split_subquestions(state["question"])
        ctx.event("agent.step", {"step": "plan", "subquestions": subs})
        return {"subquestions": subs}

    def recall_node(state: ResearchState) -> dict[str, Any]:
        ctx.check_cancel()
        return {"memories": recall(ctx, deps, spec, state["question"])}

    def research(state: ResearchState) -> dict[str, Any]:
        ctx.check_cancel()
        hits = retrieve(ctx, deps, spec, [state["question"], *state["subquestions"]], collection_ids, top_k=4)
        return {"hits": hits[:8]}

    def synthesize(state: ResearchState) -> dict[str, Any]:
        ctx.check_cancel()
        answer, blocks = answer_from_context(deps, ctx, "knowledge_answer", state["question"], state.get("hits", []))
        return {"answer": answer, "citations": citations_from_blocks(answer, state.get("hits", [])), "_blocks": blocks}

    def verify(state: ResearchState) -> dict[str, Any]:
        grounded, notes = verify_grounding(state["answer"], [(str(i + 1), h["citation"], h["content"])
                                                             for i, h in enumerate(state.get("hits", []))])
        ctx.event("agent.step", {"step": "verify", "grounded": grounded})
        return {"grounded": grounded, "notes": notes}

    def remember(state: ResearchState) -> dict[str, Any]:
        remember_episode(ctx, deps, spec, state["question"], state["answer"], state.get("grounded", False))
        output = {
            "answer": state["answer"],
            "citations": state.get("citations", []),
            "grounded": state.get("grounded", False),
            "subquestions": state["subquestions"],
            "sources_consulted": len(state.get("hits", [])),
            "notes": state.get("notes", []),
        }
        return {"output": output}

    graph = StateGraph(ResearchState)
    for name, fn in [("plan", plan), ("recall", recall_node), ("research", research),
                     ("synthesize", synthesize), ("verify", verify), ("remember", remember)]:
        graph.add_node(name, fn)
    graph.add_edge(START, "plan")
    graph.add_edge("plan", "recall")
    graph.add_edge("recall", "research")
    graph.add_edge("research", "synthesize")
    graph.add_edge("synthesize", "verify")
    graph.add_edge("verify", "remember")
    graph.add_edge("remember", END)
    return graph.compile(checkpointer=checkpointer)


DEFAULT_SYSTEM_PROMPT = (
    "Research the question across approved collections. Decompose it into sub-questions, "
    "retrieve evidence for each, and answer with citations. Report when evidence is missing."
)

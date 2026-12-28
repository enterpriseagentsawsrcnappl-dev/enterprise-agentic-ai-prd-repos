"""Enterprise workflow agent (PRD-018 reference app 2), implemented as a LangGraph StateGraph.

Flow: classify intent -> lookup tickets (read-only tool) -> plan action ->
approval gate (human-in-the-loop, LangGraph interrupt) -> execute (approved side effect only) -> summarize.

The approval gate is the critical control. A side-effecting tool can run only when:
  1. the gate created a pending approval row for this run and gate key;
  2. a human with approvals:decide approved it through the API (status = approved);
  3. the ToolGateway still evaluates policy with approved=true (defence in depth).
Rejected or expired approvals end the run without any side effect.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from agentic.agent_sdk.contracts import AgentSpec, RunContext
from agentic.agents.common import AgentDeps, citations_from_blocks, context_prompt, remember_episode
from agentic.llm.offline import extract_answer

TEMPLATE = "workflow"
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_TICKET = re.compile(r"TKT-\d{4,}")


class WorkflowState(TypedDict, total=False):
    message: str
    intent: str
    title: str
    priority: str
    lookup: list[dict[str, Any]]
    action: dict[str, Any] | None
    approval: dict[str, Any] | None
    approved: bool
    result: dict[str, Any] | None
    output: dict[str, Any]


def classify_intent(message: str) -> tuple[str, str, str]:
    """Return (intent, title, priority). Rule-based; the LLM is used for the summary only."""
    lower = message.lower()
    priority = "high" if re.search(r"urgent|critical|outage|asap|severity", lower) else "medium"
    title = re.sub(r"\s+", " ", message.strip())[:120] or "Request from workflow agent"
    if len(title) < 5:
        title = "Workflow request"
    if re.search(r"\b(notify|email|inform|tell)\b", lower):
        return "notify", title, priority
    if re.search(r"\b(create|open|raise|log|file)\b.*\b(ticket|incident|request)\b", lower):
        return "create", title, priority
    return "status", title, priority


def _gate_key(tool: str, arguments: dict[str, Any]) -> str:
    digest = hashlib.sha256(json.dumps({"t": tool, "a": arguments}, sort_keys=True).encode()).hexdigest()
    return f"{tool}:{digest[:16]}"


def build_graph(ctx: RunContext, deps: AgentDeps, spec: AgentSpec, collection_ids: list[str], checkpointer: Any):
    def classify(state: WorkflowState) -> dict[str, Any]:
        ctx.check_cancel()
        intent, title, priority = classify_intent(state["message"])
        ctx.event("agent.step", {"step": "classify", "intent": intent, "priority": priority})
        return {"intent": intent, "title": title, "priority": priority}

    def lookup(state: WorkflowState) -> dict[str, Any]:
        ctx.check_cancel()
        query = " ".join(w for w in re.findall(r"[A-Za-z]{4,}", state["message"]) if w.lower() not in
                         {"create", "ticket", "notify", "please", "about", "with"})[:200] or "open"
        outcome = deps.gateway.invoke(ctx, "tickets.search", {"query": query, "status": "any"})
        tickets = outcome.output["tickets"] if outcome.status == "succeeded" and outcome.output else []
        return {"lookup": tickets}

    def plan(state: WorkflowState) -> dict[str, Any]:
        ctx.check_cancel()
        intent = state["intent"]
        if intent == "create":
            args = {"title": state["title"], "priority": state["priority"],
                    "description": state["message"][:2000]}
            return {"action": {"tool": "tickets.create", "arguments": args, "risk": "internal_write"}}
        if intent == "notify":
            match = _TICKET.search(state["message"])
            ticket_id = match.group(0) if match else (state["lookup"][0]["id"] if state["lookup"] else None)
            email = _EMAIL.search(state["message"])
            if ticket_id is None or email is None:
                return {"action": None}
            args = {"ticket_id": ticket_id, "recipient": email.group(0), "message": state["message"][:2000]}
            return {"action": {"tool": "tickets.notify_stakeholder", "arguments": args, "risk": "external_write"}}
        return {"action": None}

    def approval_gate(state: WorkflowState) -> dict[str, Any]:
        """Create (once) and wait for a human decision. Resumes return the decided row without a second interrupt."""
        ctx.check_cancel()
        action = state.get("action")
        if action is None:
            return {"approved": False, "approval": None}
        key = _gate_key(action["tool"], action["arguments"])
        row, created = deps.approvals.get_or_create(
            tenant_id=ctx.tenant_id, run_id=ctx.run_id, gate_key=key, tool_name=action["tool"],
            risk=action["risk"], arguments=action["arguments"], requested_by=ctx.actor_id,
        )
        if row["status"] == "pending":
            if created:
                ctx.event("approval.requested", {"approval_id": str(row["id"]), "tool": action["tool"],
                                                  "risk": action["risk"], "expires_at": row["expires_at"].isoformat()})
                deps.set_status(ctx.run_id, "waiting_approval")
                ctx.event("run.waiting_approval", {"approval_id": str(row["id"])})
            interrupt({"approval_id": str(row["id"]), "tool": action["tool"]})
            row = deps.approvals.get(ctx.tenant_id, str(row["id"]))
        approved = row["status"] == "approved"
        ctx.event("approval.decided", {"approval_id": str(row["id"]), "status": row["status"]})
        return {"approved": approved, "approval": {"id": str(row["id"]), "status": row["status"]}}

    def execute(state: WorkflowState) -> dict[str, Any]:
        ctx.check_cancel()
        action = state.get("action")
        if action is None:
            return {"result": None}
        if not state.get("approved"):
            return {"result": {"status": "rejected", "detail": "Approver rejected or the approval expired; no change was made."}}
        outcome = deps.gateway.invoke(ctx, action["tool"], action["arguments"], approved=True)
        return {"result": {"status": outcome.status, "tool": action["tool"], "output": outcome.output,
                           "error_code": outcome.error_code}}

    def summarize(state: WorkflowState) -> dict[str, Any]:
        facts = []
        for t in state.get("lookup", [])[:5]:
            facts.append(f"Ticket {t['id']} is {t['status']} with priority {t.get('priority', 'n/a')}: {t['title']}.")
        if state.get("result"):
            res = state["result"]
            if res.get("status") == "succeeded" and res.get("output"):
                out = res["output"]
                ticket = out.get("ticket")
                if ticket:
                    facts.append(f"Created ticket {ticket['id']} titled {ticket['title']} with status {ticket['status']}.")
                delivery = out.get("delivery")
                if delivery:
                    facts.append(f"Stakeholder notification status is {delivery['status']}.")
            else:
                facts.append(res.get("detail", f"Action ended with status {res.get('status')}."))
        if not facts:
            facts.append("No matching tickets were found and no action was requested.")
        question = state["message"]
        blocks = [(str(i + 1), f"ticketing:{i + 1}", f) for i, f in enumerate(facts)]
        text = deps.llm.invoke(ctx, context_prompt("summarize_ticket", question, blocks),
                               purpose="summarize_ticket", classification="internal")
        if "[" not in text:  # ensure a citation marker even when the model omits one
            text = extract_answer(question, blocks)[0]
        citations = citations_from_blocks(text, [{"citation": b[1], "file_name": "ticketing", "chunk_id": b[0],
                                                  "content": b[2], "page": None} for b in blocks])
        remember_episode(ctx, deps, spec, question, text, grounded=True)
        output = {
            "answer": text,
            "citations": citations,
            "grounded": True,
            "intent": state["intent"],
            "action": ({"tool": state["action"]["tool"], "risk": state["action"]["risk"],
                        "status": (state.get("result") or {}).get("status", "not_executed")}
                       if state.get("action") else None),
            "approval": state.get("approval"),
        }
        return {"output": output}

    def route_after_plan(state: WorkflowState) -> str:
        return "approval_gate" if state.get("action") else "summarize"

    def route_after_gate(state: WorkflowState) -> str:
        return "execute" if state.get("action") else "summarize"

    graph = StateGraph(WorkflowState)
    for name, fn in [("classify", classify), ("lookup", lookup), ("plan", plan), ("approval_gate", approval_gate),
                     ("execute", execute), ("summarize", summarize)]:
        graph.add_node(name, fn)
    graph.add_edge(START, "classify")
    graph.add_edge("classify", "lookup")
    graph.add_edge("lookup", "plan")
    graph.add_conditional_edges("plan", route_after_plan, {"approval_gate": "approval_gate", "summarize": "summarize"})
    graph.add_conditional_edges("approval_gate", route_after_gate, {"execute": "execute", "summarize": "summarize"})
    graph.add_edge("execute", "summarize")
    graph.add_edge("summarize", END)
    return graph.compile(checkpointer=checkpointer)


DEFAULT_SYSTEM_PROMPT = (
    "Triage service-desk requests, look up related tickets, and propose actions. "
    "Every create or notify action needs human approval before it runs."
)

"""Unit tests for the PRD-015 workflow agent: intent rules, approval gate and LangGraph nodes.

Every collaborator (tool gateway, approvals, LLM, memory) is an in-memory fake.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
import uuid

import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from agentic.agent_sdk.contracts import AgentSpec, RunCancelled, RunContext
from agentic.agents.common import AgentDeps
from agentic.workflows.workflow_agent import (
    DEFAULT_SYSTEM_PROMPT,
    TEMPLATE,
    _gate_key,
    build_graph,
    classify_intent,
)


# --- fakes -------------------------------------------------------------------

@dataclass
class Outcome:
    status: str
    output: dict[str, Any] | None = None
    error_code: str | None = None


class FakeGateway:
    """Stands in for ToolGateway. Records every call; returns scripted outcomes per tool."""

    def __init__(self, tickets=None, create_status="succeeded", notify_status="succeeded"):
        self.tickets = tickets if tickets is not None else []
        self.create_status = create_status
        self.notify_status = notify_status
        self.calls: list[tuple[str, dict, bool]] = []

    def invoke(self, ctx, tool, arguments, approved=False):
        self.calls.append((tool, dict(arguments), approved))
        if tool == "tickets.search":
            return Outcome("succeeded", {"tickets": self.tickets})
        if tool == "tickets.create":
            if self.create_status != "succeeded":
                return Outcome(self.create_status, None, error_code="POLICY_DENIED")
            return Outcome("succeeded", {"ticket": {"id": "TKT-9001", "title": arguments["title"],
                                                     "status": "open"}})
        if tool == "tickets.notify_stakeholder":
            if self.notify_status != "succeeded":
                return Outcome(self.notify_status, None, error_code="EGRESS_DENIED")
            return Outcome("succeeded", {"delivery": {"status": "sent"}})
        raise AssertionError(f"unexpected tool {tool}")

    def called(self, tool):
        return [c for c in self.calls if c[0] == tool]


class FakeApprovals:
    def __init__(self):
        self.rows: dict[str, dict] = {}
        self.by_key: dict[tuple, str] = {}

    def get_or_create(self, *, tenant_id, run_id, gate_key, tool_name, risk, arguments, requested_by):
        key = (tenant_id, run_id, gate_key)
        if key in self.by_key:
            return self.rows[self.by_key[key]], False
        approval_id = str(uuid.uuid4())
        row = {"id": approval_id, "status": "pending", "tool_name": tool_name, "risk": risk,
               "arguments": arguments, "requested_by": requested_by, "gate_key": gate_key,
               "expires_at": datetime.now(timezone.utc) + timedelta(minutes=60)}
        self.rows[approval_id] = row
        self.by_key[key] = approval_id
        return row, True

    def get(self, tenant_id, approval_id):
        return self.rows[approval_id]

    def decide(self, approval_id, status):
        self.rows[approval_id]["status"] = status


class FakeLLM:
    """Stands in for LLMGateway.invoke: records the prompt and returns a fixed cited answer."""

    def __init__(self, text="Here is the summary [1]."):
        self.text = text
        self.prompts: list[tuple[str, str]] = []

    def invoke(self, ctx, messages, *, purpose, classification):
        self.prompts.append((purpose, messages[-1].content))
        return self.text


class FakeMemory:
    def __init__(self, enabled=False):
        self._enabled = enabled
        self.writes: list[dict] = []

    def enabled(self, tenant_id):
        return self._enabled

    def write(self, **kwargs):
        self.writes.append(kwargs)


@dataclass
class Harness:
    gateway: FakeGateway
    approvals: FakeApprovals
    llm: FakeLLM
    statuses: list[tuple[str, str]] = field(default_factory=list)
    events: list[tuple[str, dict]] = field(default_factory=list)
    ctx: RunContext | None = None

    def deps(self) -> AgentDeps:
        return AgentDeps(
            knowledge=None, gateway=self.gateway, llm=self.llm, memory=FakeMemory(),
            approvals=self.approvals,
            set_status=lambda run_id, status: self.statuses.append((run_id, status)),
        )


def _make(message: str, *, gateway=None, approvals=None, llm=None, cancelled=False, principal=None):
    h = Harness(gateway or FakeGateway(), approvals or FakeApprovals(), llm or FakeLLM())
    h.ctx = RunContext(
        tenant_id="tenant-a", actor_id="user-1", roles=("analyst",), permissions=frozenset(),
        allowed_classifications=("internal",), trace_id="trace-1", run_id="run-1",
        principal_id=principal, token_budget=100000,
        emit=lambda kind, data: h.events.append((kind, data)),
        is_cancelled=lambda: cancelled,
    )
    spec = AgentSpec(name="wf", template="workflow", framework="langgraph",
                     system_prompt=DEFAULT_SYSTEM_PROMPT, memory_enabled=False)
    graph = build_graph(h.ctx, h.deps(), spec, [], MemorySaver())
    return h, graph


def _config(thread: str) -> dict:
    return {"configurable": {"thread_id": thread}}


def _event_kinds(h: Harness) -> list[str]:
    return [kind for kind, _ in h.events]


# --- intent classification and gate key ------------------------------------------

def test_intent_create_needs_action_verb_and_object():
    assert classify_intent("Please open a ticket for the printer")[0] == "create"
    assert classify_intent("raise incident for VPN outage")[0] == "create"


def test_intent_notify_wins_over_create_words():
    assert classify_intent("Create a ticket and email the owner jane@example.com")[0] == "notify"
    assert classify_intent("tell the requester the fix is live")[0] == "notify"


def test_intent_defaults_to_status_when_no_action_requested():
    assert classify_intent("What is the status of the VPN ticket?")[0] == "status"


def test_priority_is_high_for_urgent_wording_and_medium_otherwise():
    assert classify_intent("URGENT: payroll outage")[1:] == ("URGENT: payroll outage", "high")
    assert classify_intent("printer is jammed")[2] == "medium"


def test_title_is_whitespace_collapsed_and_truncated_to_120_characters():
    long_message = "word   " * 40
    title = classify_intent(long_message)[1]
    assert len(title) == 120
    assert "  " not in title


def test_blank_message_gets_generic_title():
    assert classify_intent("   ")[1] == "Request from workflow agent"


def test_very_short_message_gets_default_title():
    assert classify_intent("ok")[1] == "Workflow request"


def test_gate_key_is_stable_per_tool_and_arguments():
    a = _gate_key("tickets.create", {"title": "x", "priority": "low"})
    assert a == _gate_key("tickets.create", {"priority": "low", "title": "x"})
    assert a != _gate_key("tickets.create", {"title": "y", "priority": "low"})
    assert a.startswith("tickets.create:")
    assert len(a.split(":", 1)[1]) == 16


def test_gate_key_differs_between_tools_with_same_arguments():
    assert _gate_key("tickets.create", {"a": 1}) != _gate_key("tickets.notify_stakeholder", {"a": 1})


def test_module_constants_identify_the_template():
    assert TEMPLATE == "workflow"
    assert "approval" in DEFAULT_SYSTEM_PROMPT


# --- graph: read-only path --------------------------------------------------------

def test_status_request_runs_lookup_and_summarises_without_approval():
    tickets = [{"id": "TKT-0001", "title": "VPN drops hourly", "status": "open", "priority": "high"}]
    h, graph = _make("What is the status of the VPN ticket?", gateway=FakeGateway(tickets=tickets))

    state = graph.invoke({"message": "What is the status of the VPN ticket?"}, _config("s1"))

    assert "__interrupt__" not in state
    assert h.gateway.calls == [("tickets.search", {"query": "What status", "status": "any"}, False)]
    assert state["intent"] == "status"
    assert state["action"] is None
    assert state.get("approval") is None  # the gate never runs without an action
    assert h.approvals.rows == {}
    purpose, prompt = h.llm.prompts[-1]
    assert purpose == "summarize_ticket"
    assert "Ticket TKT-0001 is open with priority high: VPN drops hourly." in prompt
    output = state["output"]
    assert output["grounded"] is True
    assert output["intent"] == "status"
    assert output["action"] is None
    assert output["answer"] == "Here is the summary [1]."
    assert [c["n"] for c in output["citations"]] == [1]
    assert "agent.step" in _event_kinds(h)


def test_lookup_uses_open_when_message_has_no_long_words():
    h, graph = _make("hi!")
    graph.invoke({"message": "hi!"}, _config("s2"))
    assert h.gateway.calls[0][1]["query"] == "open"


def test_summary_reports_no_matches_when_search_is_empty():
    h, graph = _make("status of nothing")
    graph.invoke({"message": "status of nothing"}, _config("s3"))
    _, prompt = h.llm.prompts[-1]
    assert "No matching tickets were found and no action was requested." in prompt


def test_failed_search_is_treated_as_no_tickets():
    class FailingSearch(FakeGateway):
        def invoke(self, ctx, tool, arguments, approved=False):
            if tool == "tickets.search":
                return Outcome("failed", None, error_code="TIMEOUT")
            return super().invoke(ctx, tool, arguments, approved)

    h, graph = _make("status of printer", gateway=FailingSearch())
    state = graph.invoke({"message": "status of printer"}, _config("s4"))
    assert state["lookup"] == []


def test_cancelled_run_stops_at_first_node():
    h, graph = _make("status please", cancelled=True)
    with pytest.raises(RunCancelled):
        graph.invoke({"message": "status please"}, _config("s5"))
    assert h.gateway.calls == []


# --- graph: create path with approval gate ------------------------------------------

def test_create_request_pauses_for_approval_and_records_pending_row():
    h, graph = _make("Please open a ticket for the printer on floor 3")

    state = graph.invoke({"message": "Please open a ticket for the printer on floor 3"}, _config("c1"))

    assert "__interrupt__" in state
    assert len(h.approvals.rows) == 1
    row = next(iter(h.approvals.rows.values()))
    assert row["status"] == "pending"
    assert row["tool_name"] == "tickets.create"
    assert row["risk"] == "internal_write"
    assert row["requested_by"] == "user-1"
    assert row["gate_key"] == _gate_key("tickets.create", row["arguments"])
    assert h.gateway.called("tickets.create") == []  # nothing executes before a decision
    assert h.statuses == [("run-1", "waiting_approval")]
    assert "approval.requested" in _event_kinds(h)
    assert "run.waiting_approval" in _event_kinds(h)


def test_approved_create_executes_once_and_summary_cites_the_new_ticket():
    h, graph = _make("Please open a ticket for the printer on floor 3")
    graph.invoke({"message": "Please open a ticket for the printer on floor 3"}, _config("c2"))
    approval_id = next(iter(h.approvals.rows))
    h.approvals.decide(approval_id, "approved")

    state = graph.invoke(Command(resume=True), _config("c2"))

    created = h.gateway.called("tickets.create")
    assert len(created) == 1
    assert created[0][2] is True  # executed with approved=True
    assert created[0][1]["priority"] == "medium"
    assert state["result"]["status"] == "succeeded"
    assert state["approval"] == {"id": approval_id, "status": "approved"}
    _, prompt = h.llm.prompts[-1]
    assert "Created ticket TKT-9001 titled" in prompt
    action = state["output"]["action"]
    assert action == {"tool": "tickets.create", "risk": "internal_write", "status": "succeeded"}
    assert "approval.decided" in _event_kinds(h)


def test_rejected_create_makes_no_change_and_says_so():
    h, graph = _make("Please open a ticket for the printer on floor 3")
    graph.invoke({"message": "Please open a ticket for the printer on floor 3"}, _config("c3"))
    h.approvals.decide(next(iter(h.approvals.rows)), "rejected")

    state = graph.invoke(Command(resume=True), _config("c3"))

    assert h.gateway.called("tickets.create") == []
    assert state["result"]["status"] == "rejected"
    _, prompt = h.llm.prompts[-1]
    assert "Approver rejected or the approval expired; no change was made." in prompt
    assert state["output"]["action"]["status"] == "rejected"


def test_expired_approval_is_treated_as_rejection():
    h, graph = _make("Please open a ticket for the printer on floor 3")
    graph.invoke({"message": "Please open a ticket for the printer on floor 3"}, _config("c4"))
    h.approvals.decide(next(iter(h.approvals.rows)), "expired")

    state = graph.invoke(Command(resume=True), _config("c4"))

    assert h.gateway.called("tickets.create") == []
    assert state["result"]["status"] == "rejected"


def test_failed_side_effect_is_reported_in_summary():
    h, graph = _make("Please open a ticket for the printer on floor 3",
                     gateway=FakeGateway(create_status="denied"))
    graph.invoke({"message": "Please open a ticket for the printer on floor 3"}, _config("c5"))
    h.approvals.decide(next(iter(h.approvals.rows)), "approved")

    state = graph.invoke(Command(resume=True), _config("c5"))

    assert state["result"] == {"status": "denied", "tool": "tickets.create", "output": None,
                               "error_code": "POLICY_DENIED"}
    _, prompt = h.llm.prompts[-1]
    assert "Action ended with status denied." in prompt


def test_existing_decided_approval_skips_interrupt_and_runs_directly():
    approvals = FakeApprovals()
    h, graph = _make("Please open a ticket for the printer on floor 3", approvals=approvals)
    # Pre-create an approved row with the exact gate key the graph will compute.
    args = {"title": "Please open a ticket for the printer on floor 3", "priority": "medium",
            "description": "Please open a ticket for the printer on floor 3"}
    key = _gate_key("tickets.create", args)
    approvals.get_or_create(tenant_id="tenant-a", run_id="run-1", gate_key=key, tool_name="tickets.create",
                            risk="internal_write", arguments=args, requested_by="user-1")
    approvals.decide(next(iter(approvals.rows)), "approved")

    state = graph.invoke({"message": "Please open a ticket for the printer on floor 3"}, _config("c6"))

    assert "__interrupt__" not in state
    assert len(h.gateway.called("tickets.create")) == 1
    assert h.statuses == []  # no waiting_approval transition: the row already existed


# --- graph: notify path -----------------------------------------------------------

def test_notify_with_ticket_and_email_requests_external_write_approval():
    h, graph = _make("Notify jane@example.com that TKT-0042 is fixed")

    state = graph.invoke({"message": "Notify jane@example.com that TKT-0042 is fixed"}, _config("n1"))

    assert "__interrupt__" in state
    row = next(iter(h.approvals.rows.values()))
    assert row["tool_name"] == "tickets.notify_stakeholder"
    assert row["risk"] == "external_write"
    assert row["arguments"]["ticket_id"] == "TKT-0042"
    assert row["arguments"]["recipient"] == "jane@example.com"


def test_notify_uses_first_lookup_ticket_when_message_has_no_ticket_id():
    tickets = [{"id": "TKT-0007", "title": "Mailbox full", "status": "open"}]
    h, graph = _make("Notify jane@example.com about the mailbox", gateway=FakeGateway(tickets=tickets))

    graph.invoke({"message": "Notify jane@example.com about the mailbox"}, _config("n2"))

    row = next(iter(h.approvals.rows.values()))
    assert row["arguments"]["ticket_id"] == "TKT-0007"


def test_notify_without_email_is_not_actionable():
    h, graph = _make("Notify the team that TKT-0042 is fixed")
    state = graph.invoke({"message": "Notify the team that TKT-0042 is fixed"}, _config("n3"))
    assert state["action"] is None
    assert h.approvals.rows == {}


def test_notify_without_any_ticket_is_not_actionable():
    h, graph = _make("Notify jane@example.com about the outage")
    state = graph.invoke({"message": "Notify jane@example.com about the outage"}, _config("n4"))
    assert state["action"] is None
    assert h.approvals.rows == {}


def test_approved_notification_reports_delivery_in_summary():
    h, graph = _make("Notify jane@example.com that TKT-0042 is fixed")
    graph.invoke({"message": "Notify jane@example.com that TKT-0042 is fixed"}, _config("n5"))
    h.approvals.decide(next(iter(h.approvals.rows)), "approved")

    state = graph.invoke(Command(resume=True), _config("n5"))

    assert state["result"]["status"] == "succeeded"
    _, prompt = h.llm.prompts[-1]
    assert "Stakeholder notification status is sent." in prompt


def test_failed_notification_is_reported_with_its_status():
    h, graph = _make("Notify jane@example.com that TKT-0042 is fixed",
                     gateway=FakeGateway(notify_status="denied"))
    graph.invoke({"message": "Notify jane@example.com that TKT-0042 is fixed"}, _config("n6"))
    h.approvals.decide(next(iter(h.approvals.rows)), "approved")

    state = graph.invoke(Command(resume=True), _config("n6"))

    assert state["result"]["status"] == "denied"
    assert state["output"]["action"]["status"] == "denied"


def test_summary_writes_episode_memory_when_principal_and_memory_are_enabled():
    h = Harness(FakeGateway(), FakeApprovals(), FakeLLM())
    memory = FakeMemory(enabled=True)
    h.ctx = RunContext(
        tenant_id="tenant-a", actor_id="user-1", roles=(), permissions=frozenset(),
        allowed_classifications=("internal",), trace_id="t", run_id="run-9", principal_id="user-1",
        emit=lambda kind, data: h.events.append((kind, data)),
    )
    deps = AgentDeps(knowledge=None, gateway=h.gateway, llm=h.llm, memory=memory,
                     approvals=h.approvals, set_status=lambda *_: None)
    spec = AgentSpec(name="wf", template="workflow", framework="langgraph",
                     system_prompt=DEFAULT_SYSTEM_PROMPT, memory_enabled=True)
    graph = build_graph(h.ctx, deps, spec, [], MemorySaver())

    graph.invoke({"message": "status of the printer"}, _config("m1"))

    assert len(memory.writes) == 1
    assert memory.writes[0]["memory_type"] == "episodic"
    assert memory.writes[0]["provenance"]["run_id"] == "run-9"
    assert "agent.step" in _event_kinds(h)


def test_resume_while_still_pending_fails_closed_without_side_effect():
    h, graph = _make("Please open a ticket for the printer on floor 3")
    graph.invoke({"message": "Please open a ticket for the printer on floor 3"}, _config("p1"))

    state = graph.invoke(Command(resume=True), _config("p1"))  # no human decision was recorded

    assert h.gateway.called("tickets.create") == []
    assert state["approved"] is False
    assert state["approval"]["status"] == "pending"
    assert state["result"]["status"] == "rejected"


def test_uncited_model_answer_is_replaced_by_extractive_answer_with_marker():
    tickets = [{"id": "TKT-0001", "title": "VPN drops hourly", "status": "open", "priority": "high"}]
    h, graph = _make("What is the status of the VPN ticket?", gateway=FakeGateway(tickets=tickets),
                     llm=FakeLLM(text="A plain answer without any citation marker."))

    state = graph.invoke({"message": "What is the status of the VPN ticket?"}, _config("u1"))

    assert "[" in state["output"]["answer"]
    assert state["output"]["answer"] != "A plain answer without any citation marker."

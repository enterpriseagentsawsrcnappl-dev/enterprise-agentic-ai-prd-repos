"""Unit tests for agentic/runtime/runtime.py: run state machine, approval pause/resume, cancel, budgets.

The database is an in-memory fake that answers the runtime's SQL by table name. The LangGraph
checkpointer is a MemorySaver substituted for PostgresSaver, so the real knowledge graph and a
small interrupt graph run without Postgres.
"""

from __future__ import annotations

import json
import operator
from typing import Annotated, Any, TypedDict
from uuid import uuid4

import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from agentic.agent_sdk.contracts import BudgetExceeded, RunCancelled
from agentic.agents import knowledge_assistant
from agentic.core.config import Settings
from agentic.core.errors import AppError
from agentic.runtime import runtime as runtime_module
from agentic.runtime.runtime import AgentRuntime
from tests.unit.support_prd_003_agent_hub import FakeGateway, FakeLLM, FakeMemory, make_deps, make_hit

LEAVE_HIT = make_hit("c1", "Sixteen weeks of paid parental leave are provided.", score=0.9,
                     citation="policy.pdf#c1", file_name="policy.pdf", page=1)


class RuntimeDB:
    """Answers the runtime's queries from in-memory rows; records every write."""

    def __init__(self, run=None, agent=None, user=None, tenant_budget=None, collections=None):
        self.run = run
        self.agent = agent
        self.user = user
        self.tenant_budget = tenant_budget
        self.collections = collections or []
        self.writes: list[tuple[str, tuple]] = []

    def fetch_one(self, sql, params=()):
        if "FROM agent_runs WHERE id" in sql:
            return self.run
        if "FROM agents WHERE id" in sql:
            return self.agent
        if "FROM users WHERE" in sql:
            return self.user
        if "FROM tenant_settings" in sql:
            return {"max_tokens_per_run": self.tenant_budget} if self.tenant_budget is not None else None
        if "SELECT cancel_requested FROM agent_runs" in sql:
            return {"cancel_requested": self.run["cancel_requested"]} if self.run else None
        if "SELECT tenant_id, trace_id FROM agent_runs" in sql:
            return {"tenant_id": self.run["tenant_id"], "trace_id": self.run["trace_id"]} if self.run else None
        raise AssertionError(f"unexpected fetch_one: {sql}")

    def fetch_all(self, sql, params=()):
        assert "knowledge_collections" in sql
        return list(self.collections)

    def execute(self, sql, params=()):
        self.writes.append((sql, tuple(params)))
        return 1

    def status_writes(self):
        return [p for s, p in self.writes if "SET status" in s]


class RecordingEvents:
    def __init__(self):
        self.emitted: list[dict[str, Any]] = []

    def emit(self, *, tenant_id, run_id, trace_id, event_type, data):
        self.emitted.append({"tenant_id": tenant_id, "run_id": run_id, "trace_id": trace_id,
                             "event_type": event_type, "data": data})

    def types(self):
        return [e["event_type"] for e in self.emitted]


class FakeCheckpointerContext:
    def __init__(self, saver):
        self.saver = saver

    def __enter__(self):
        return self.saver

    def __exit__(self, *exc):
        return False


class InMemoryCheckpointer(MemorySaver):
    """MemorySaver with the setup() call that PostgresSaver exposes."""

    def setup(self):
        return None


class FakePostgresSaver:
    saver = InMemoryCheckpointer()

    @classmethod
    def from_conn_string(cls, dsn):
        return FakeCheckpointerContext(cls.saver)


@pytest.fixture(autouse=True)
def memory_checkpointer(monkeypatch):
    FakePostgresSaver.saver = InMemoryCheckpointer()
    monkeypatch.setattr(runtime_module, "PostgresSaver", FakePostgresSaver)
    yield


def _run_row(**overrides):
    row = {"id": str(uuid4()), "status": "queued", "agent_id": "agent-1", "created_by": "user-1",
           "tenant_id": "tenant-1", "trace_id": "trace-1", "input": {"message": "How many weeks of parental leave?"},
           "principal_id": "principal-1", "cancel_requested": False}
    row.update(overrides)
    return row


def _agent_row(template="knowledge", framework="langgraph", configuration=None):
    return {"id": "agent-1", "name": "kb", "template": template, "framework": framework, "version": 3,
            "configuration": configuration if configuration is not None else
            {"system_prompt": "s", "tools": ["knowledge.search"], "knowledge_collection_ids": ["col-1"],
             "max_steps": 8, "token_budget": 20000, "memory_enabled": True}}


def _user_row(roles=("analyst",)):
    return {"id": "user-1", "roles": list(roles)}


def _settings(**kw):
    return Settings(database_url="postgresql://unused", worker_threads=2, **kw)


def _runtime(db, deps=None, events=None):
    deps = deps or make_deps(gateway=FakeGateway(responses={"knowledge.search": {"hits": [LEAVE_HIT]}}),
                             llm=FakeLLM(reply="Sixteen weeks of paid parental leave [1]."))
    events = events or RecordingEvents()
    rt = AgentRuntime(db=db, settings=_settings(), deps=deps, events=events)
    return rt, events


def _db(run=None, agent=None, user=None, **kw):
    run = run or _run_row()
    return RuntimeDB(run=run, agent=agent or _agent_row(), user=user or _user_row(), **kw)


# ---- happy path and lifecycle --------------------------------------------

def test_langgraph_knowledge_run_succeeds_and_emits_lifecycle_events():
    run = _run_row()
    db = _db(run=run, tenant_budget=5000)
    rt, events = _runtime(db)
    rt._execute(run["id"], None)

    assert "SET status = 'running'" in db.writes[0][0]
    final_sql, final_params = [(s, p) for s, p in db.writes if "completed_at" in s][-1]
    assert final_params[0] == "succeeded" and final_params[1] is None
    output = json.loads(final_params[2])
    assert output["grounded"] is True and output["answer"].startswith("Sixteen weeks")
    assert output["citations"][0]["file_name"] == "policy.pdf"
    assert events.types()[0] == "run.started"
    assert events.types()[-1] == "run.succeeded"
    succeeded = events.emitted[-1]["data"]
    assert succeeded["status"] == "succeeded" and "usage" in succeeded and "output" in succeeded
    assert succeeded["usage"]["model_calls"] == 0  # the fake LLM does not record usage
    started = events.emitted[0]["data"]
    assert started == {"agent": "kb", "framework": "langgraph", "template": "knowledge", "agent_version": 3}
    # Usage is persisted alongside the terminal state.
    assert any("usage = %s::jsonb" in s for s, _ in db.writes)


def test_run_uses_tenant_default_collection_when_none_configured():
    run = _run_row(input={"message": "How many weeks of parental leave?"})
    agent = _agent_row(configuration={"tools": [], "knowledge_collection_ids": []})
    db = _db(run=run, agent=agent, collections=[{"id": "col-db"}])
    gateway = FakeGateway(responses={"knowledge.search": {"hits": [LEAVE_HIT]}})
    rt, events = _runtime(db, deps=make_deps(gateway=gateway, llm=FakeLLM()))
    rt._execute(run["id"], None)
    assert gateway.calls[0][1]["collection_id"] == "col-db"
    assert events.types()[-1] == "run.succeeded"


def test_input_collection_ids_override_configuration():
    run = _run_row(input={"message": "parental leave weeks", "collection_ids": ["col-input"]})
    gateway = FakeGateway(responses={"knowledge.search": {"hits": [LEAVE_HIT]}})
    db = _db(run=run)
    rt, _ = _runtime(db, deps=make_deps(gateway=gateway, llm=FakeLLM()))
    rt._execute(run["id"], None)
    assert gateway.calls[0][1]["collection_id"] == "col-input"


def test_terminal_run_is_left_untouched():
    run = _run_row(status="succeeded")
    db = _db(run=run)
    rt, events = _runtime(db)
    rt._execute(run["id"], None)
    assert db.writes == [] and events.emitted == []


def test_token_budget_is_min_of_agent_and_tenant_limits(monkeypatch):
    captured = {}
    real_context = runtime_module.RunContext

    def spy(**kwargs):
        captured["budget"] = kwargs["token_budget"]
        return real_context(**kwargs)

    monkeypatch.setattr(runtime_module, "RunContext", spy)
    run = _run_row()
    rt, _ = _runtime(_db(run=run, tenant_budget=1500))
    rt._execute(run["id"], None)
    assert captured["budget"] == 1500


def test_tenant_token_budget_defaults_when_no_settings_row():
    rt, _ = _runtime(_db(tenant_budget=None))
    assert rt._tenant_token_budget("tenant-1") == 20000
    rt2, _ = _runtime(_db(tenant_budget=777))
    assert rt2._tenant_token_budget("tenant-1") == 777


# ---- failures -------------------------------------------------------------

def test_missing_run_raises_not_found_and_worker_marks_crash():
    db = RuntimeDB(run=None, agent=None, user=None)
    rt, events = _runtime(db)
    with pytest.raises(AppError) as exc:
        rt._load("missing")
    assert exc.value.status_code == 404
    rt._safe_execute("missing", None)  # the worker swallows the error and records a crash
    assert db.status_writes()[-1][:2] == ("failed", "RUN_CRASHED")


def test_missing_agent_or_user_is_invalid_state():
    run = _run_row()
    rt, _ = _runtime(RuntimeDB(run=run, agent=None, user=_user_row()))
    with pytest.raises(AppError) as exc:
        rt._load(run["id"])
    assert exc.value.code == "RUN_STATE_INVALID" and exc.value.status_code == 500
    rt2, _ = _runtime(RuntimeDB(run=run, agent=_agent_row(), user=None))
    with pytest.raises(AppError):
        rt2._load(run["id"])


def test_cancel_request_stops_graph_and_marks_cancelled():
    run = _run_row(cancel_requested=True)
    db = _db(run=run)
    rt, events = _runtime(db)
    rt._execute(run["id"], None)
    assert db.status_writes()[-1][:3] == ("cancelled", "RUN_CANCELLED", None)
    assert events.types()[-1] == "run.cancelled"
    assert "output" not in events.emitted[-1]["data"]


def test_budget_exceeded_marks_failed_with_budget_code(monkeypatch):
    run = _run_row(input={"message": "q"}, agent_id="agent-1")
    db = _db(run=run, agent=_agent_row(framework="strands"))
    rt, events = _runtime(db)

    def boom(**kwargs):
        raise BudgetExceeded("too big")

    monkeypatch.setattr(runtime_module, "run_knowledge_with_strands", boom)
    rt._execute(run["id"], None)
    assert db.status_writes()[-1][:2] == ("failed", "BUDGET_EXCEEDED")
    assert events.types()[-1] == "run.failed"
    assert events.emitted[-1]["data"]["error_code"] == "BUDGET_EXCEEDED"


def test_app_error_from_graph_marks_failed_with_its_code(monkeypatch):
    run = _run_row(agent_id="agent-1")
    db = _db(run=run, agent=_agent_row(framework="strands"))
    rt, events = _runtime(db)
    monkeypatch.setattr(runtime_module, "run_knowledge_with_strands",
                        lambda **kw: (_ for _ in ()).throw(AppError(503, "LLM_UNAVAILABLE", "down")))
    rt._execute(run["id"], None)
    assert db.status_writes()[-1][:2] == ("failed", "LLM_UNAVAILABLE")


def test_unexpected_exception_in_worker_is_logged_and_marked_crashed(monkeypatch):
    run = _run_row()
    db = _db(run=run)
    rt, events = _runtime(db)

    def explode(*a, **kw):
        raise RuntimeError("secret internals")

    monkeypatch.setattr(rt, "_execute", explode)
    rt._safe_execute(run["id"], None)
    status_sql, params = db.writes[-1]
    assert params[:2] == ("failed", "RUN_CRASHED")
    assert "secret internals" not in json.dumps(events.emitted)


# ---- strands framework path ------------------------------------------------

def test_strands_run_returns_framework_output(monkeypatch):
    run = _run_row()
    db = _db(run=run, agent=_agent_row(framework="strands"))
    rt, events = _runtime(db)
    seen = {}

    def fake_strands(**kwargs):
        seen.update(kwargs)
        return {"answer": "ok [1]", "citations": [], "grounded": True, "framework": "strands", "notes": []}

    monkeypatch.setattr(runtime_module, "run_knowledge_with_strands", fake_strands)
    rt._execute(run["id"], None)
    assert seen["collection_id"] == "col-1" and seen["question"].startswith("How many")
    assert events.types()[-1] == "run.succeeded"
    assert events.emitted[-1]["data"]["output"]["framework"] == "strands"


def test_strands_rejects_non_knowledge_template():
    rt, _ = _runtime(_db())
    spec = runtime_module.AgentSpec(name="w", template="workflow", framework="strands", system_prompt="")
    with pytest.raises(AppError) as exc:
        rt._run_strands(None, spec, "q", ["c"])
    assert exc.value.code == "FRAMEWORK_TEMPLATE_UNSUPPORTED" and exc.value.status_code == 422


def test_strands_requires_a_collection():
    rt, _ = _runtime(_db())
    spec = runtime_module.AgentSpec(name="k", template="knowledge", framework="strands", system_prompt="")
    with pytest.raises(AppError) as exc:
        rt._run_strands(None, spec, "q", [])
    assert exc.value.code == "NO_COLLECTION"


# ---- approval gate: pause and resume ---------------------------------------

class GateState(TypedDict, total=False):
    question: str
    trail: Annotated[list[str], operator.add]
    output: dict[str, Any]


def _gate_module():
    """A tiny template with one approval gate, shaped like the workflow templates."""

    def build_graph(ctx, deps, spec, collection_ids, checkpointer):
        def gate(state: GateState) -> dict[str, Any]:
            decision = interrupt({"approval_needed": True})
            return {"trail": ["gate"], "output": {"answer": f"decided:{decision['decision']}", "citations": []}}

        graph = StateGraph(GateState)
        graph.add_node("gate", gate)
        graph.add_edge(START, "gate")
        graph.add_edge("gate", END)
        return graph.compile(checkpointer=checkpointer)

    import types
    module = types.ModuleType("gate_template")
    module.build_graph = build_graph
    return module


def test_langgraph_gate_pauses_then_resumes_to_success(monkeypatch):
    monkeypatch.setitem(runtime_module.TEMPLATES, "gate", _gate_module())
    run = _run_row(input={"message": "approve?"})
    db = _db(run=run, agent=_agent_row(template="gate"))
    rt, events = _runtime(db)

    rt._execute(run["id"], None)  # first pass stops at the interrupt
    assert "run.succeeded" not in events.types()
    assert "SET status = 'running'" in db.writes[0][0]  # paused: no terminal status written
    assert not any("completed_at" in s for s, _ in db.writes)

    rt._execute(run["id"], {"decision": "approve"})  # resume with the human decision
    assert events.types()[-1] == "run.succeeded"
    assert events.types().count("run.started") == 1  # not re-announced on resume
    output = events.emitted[-1]["data"]["output"]
    assert output["answer"] == "decided:approve"


def test_resume_after_terminal_state_is_a_no_op(monkeypatch):
    monkeypatch.setitem(runtime_module.TEMPLATES, "gate", _gate_module())
    run = _run_row(status="cancelled")
    db = _db(run=run, agent=_agent_row(template="gate"))
    rt, events = _runtime(db)
    rt._execute(run["id"], {"decision": "reject"})
    assert db.writes == [] and events.emitted == []


# ---- submit / resume / shutdown --------------------------------------------

def test_submit_and_resume_run_on_pool_and_track_futures(monkeypatch):
    rt, _ = _runtime(_db())
    calls = []
    monkeypatch.setattr(rt, "_safe_execute", lambda run_id, decision: calls.append((run_id, decision)))
    rt.submit("run-a")
    rt._futures["run-a"].result(timeout=5)
    rt.resume("run-b", {"decision": "approve"})
    rt._futures["run-b"].result(timeout=5)
    assert calls == [("run-a", None), ("run-b", {"decision": "approve"})]
    rt.shutdown()


def test_cancel_check_reads_the_database_flag():
    rt, _ = _runtime(_db(run=_run_row(cancel_requested=True)))
    assert rt._cancel_requested("run-1") is True
    rt2, _ = _runtime(RuntimeDB(run=None))
    assert rt2._cancel_requested("missing") is False


def test_set_terminal_without_run_row_still_updates_status_but_emits_nothing():
    db = RuntimeDB(run=None)
    rt, events = _runtime(db)
    rt._set_terminal("gone", "failed", "X", None, None)
    assert db.status_writes()[0][:2] == ("failed", "X")
    assert events.emitted == []


def test_set_terminal_maps_event_type_and_includes_output_and_usage():
    run = _run_row()
    db = _db(run=run)
    rt, events = _runtime(db)
    from agentic.agent_sdk.contracts import RunContext

    ctx = RunContext(tenant_id="tenant-1", actor_id="u", roles=(), permissions=frozenset(),
                     allowed_classifications=(), trace_id="t")
    ctx.usage.model_calls = 2
    rt._set_terminal(run["id"], "succeeded", None, {"answer": "a"}, ctx)
    assert events.emitted[-1]["event_type"] == "run.succeeded"
    assert events.emitted[-1]["data"]["output"] == {"answer": "a"}
    assert events.emitted[-1]["data"]["usage"]["model_calls"] == 2
    assert "error_code" not in events.emitted[-1]["data"]


def test_persist_usage_writes_json_snapshot():
    run = _run_row()
    db = _db(run=run)
    rt, _ = _runtime(db)
    from agentic.agent_sdk.contracts import RunContext

    ctx = RunContext(tenant_id="t", actor_id="u", roles=(), permissions=frozenset(),
                     allowed_classifications=(), trace_id="t")
    ctx.usage.tool_calls = 4
    rt._persist_usage(run["id"], ctx)
    sql, params = db.writes[-1]
    assert "usage = %s::jsonb" in sql
    assert json.loads(params[0])["tool_calls"] == 4 and params[1] == run["id"]

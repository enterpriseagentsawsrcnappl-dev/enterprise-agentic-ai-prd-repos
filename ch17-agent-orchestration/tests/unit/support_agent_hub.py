"""In-memory fakes shared by the agent hub unit tests (no database, LLM, tool or network calls)."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

from agentic.agent_sdk.contracts import AgentSpec, RunContext


def make_ctx(**overrides: Any) -> tuple[RunContext, list[tuple[str, dict[str, Any]]]]:
    """Return a RunContext whose events are captured in the returned list."""
    events: list[tuple[str, dict[str, Any]]] = []
    base: dict[str, Any] = dict(
        tenant_id="tenant-1", actor_id="user-1", roles=("analyst",), permissions=frozenset({"agent:run"}),
        allowed_classifications=("public", "internal"), trace_id="trace-1", run_id="run-1",
        agent_id="agent-1", agent_name="research", agent_version=1, principal_id="principal-1",
        token_budget=10_000,
    )
    base.update(overrides)
    base.setdefault("emit", lambda t, d: events.append((t, d)))
    return RunContext(**base), events


def make_spec(**overrides: Any) -> AgentSpec:
    base: dict[str, Any] = dict(name="agent", template="research", framework="langgraph",
                                system_prompt="sys", tools=("knowledge.search",))
    base.update(overrides)
    return AgentSpec(**base)


def make_hit(chunk_id: str, content: str, score: float = 0.5, citation: str | None = None,
             classification: str = "internal", file_name: str = "handbook.pdf", page: int | None = 1) -> dict[str, Any]:
    return {"chunk_id": chunk_id, "content": content, "score": score,
            "citation": citation or f"{file_name}#{chunk_id}", "classification": classification,
            "file_name": file_name, "page": page}


@dataclass
class FakeGateway:
    """Stands in for ToolGateway.invoke. responses maps (tool, query) or tool -> output dict or status."""
    responses: dict[Any, Any] = field(default_factory=dict)
    calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    def invoke(self, ctx: RunContext, tool: str, arguments: dict[str, Any]) -> Any:
        self.calls.append((tool, dict(arguments)))
        key = (tool, arguments.get("query"), arguments.get("collection_id"))
        value = self.responses.get(key, self.responses.get(tool))
        if isinstance(value, Exception):
            raise value
        if value is None:
            return SimpleNamespace(status="failed", output=None)
        if isinstance(value, str):
            return SimpleNamespace(status=value, output=None)
        return SimpleNamespace(status="succeeded", output=value)


@dataclass
class FakeLLM:
    reply: str = "Sixteen weeks of paid parental leave are provided [1]."
    calls: list[dict[str, Any]] = field(default_factory=list)

    def invoke(self, ctx: RunContext, messages: list[Any], *, purpose: str, classification: str) -> str:
        self.calls.append({"messages": messages, "purpose": purpose, "classification": classification})
        return self.reply


@dataclass
class FakeMemory:
    is_enabled: bool = True
    records: list[dict[str, Any]] = field(default_factory=list)
    written: list[dict[str, Any]] = field(default_factory=list)

    def enabled(self, tenant_id: str) -> bool:
        return self.is_enabled

    def recall(self, **kwargs: Any) -> list[dict[str, Any]]:
        self.last_recall = kwargs
        return list(self.records)

    def write(self, **kwargs: Any) -> None:
        self.written.append(kwargs)


@dataclass
class FakeApprovals:
    calls: list[dict[str, Any]] = field(default_factory=list)


def make_deps(gateway: Any = None, llm: Any = None, memory: Any = None, status_log: list | None = None) -> Any:
    from agentic.agents.common import AgentDeps

    log = status_log if status_log is not None else []
    return AgentDeps(
        knowledge=SimpleNamespace(),
        gateway=gateway or FakeGateway(),
        llm=llm or FakeLLM(),
        memory=memory or FakeMemory(),
        approvals=FakeApprovals(),
        set_status=lambda run_id, status: log.append((run_id, status)),
    )

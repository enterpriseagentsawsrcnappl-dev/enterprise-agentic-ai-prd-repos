"""Framework-neutral Agent SDK contracts (PRD-002, ADR-002).

Public API payloads never contain LangGraph or Strands objects. Adapters translate
these contracts into framework calls and back again.

  AgentSpec   - what an agent is (template, framework, tools, budgets)
  ToolSpec    - a registry tool as seen by an agent (name, risk, schemas)
  RunContext  - ExecutionContext: identity, tenant, budgets, cancellation, event sink
  RunState    - lifecycle state persisted per run
  AgentResult - validated output returned to the runtime
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

RISK_LEVELS = ("read_only", "internal_write", "external_write", "destructive", "financial")
SIDE_EFFECT_RISKS = frozenset({"internal_write", "external_write", "destructive", "financial"})


class RunState(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    WAITING_APPROVAL = "waiting_approval"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class RunCancelled(Exception):
    pass


class BudgetExceeded(Exception):
    pass


@dataclass(frozen=True)
class AgentSpec:
    name: str
    template: str  # research | workflow | knowledge
    framework: str  # langgraph | strands
    system_prompt: str
    tools: tuple[str, ...] = ()
    max_steps: int = 8
    token_budget: int = 20000
    memory_enabled: bool = True
    collection_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class ToolSpec:
    name: str
    version: str
    risk: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    required_permissions: tuple[str, ...]
    timeout_ms: int
    max_output_bytes: int
    enabled: bool = True


@dataclass
class Usage:
    model_calls: int = 0
    tool_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: float = 0.0
    estimated_cost_usd: float = 0.0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def as_dict(self) -> dict[str, Any]:
        return {
            "model_calls": self.model_calls,
            "tool_calls": self.tool_calls,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "estimated_cost_usd": round(self.estimated_cost_usd, 6),
            "latency_ms": round(self.latency_ms, 2),
        }


@dataclass
class RunContext:
    tenant_id: str
    actor_id: str
    roles: tuple[str, ...]
    permissions: frozenset[str]
    allowed_classifications: tuple[str, ...]
    trace_id: str
    run_id: str | None = None
    agent_id: str | None = None
    agent_name: str = ""
    agent_version: int | None = None
    principal_id: str | None = None
    token_budget: int = 20000
    emit: Callable[[str, dict[str, Any]], None] = field(default=lambda _t, _d: None)
    is_cancelled: Callable[[], bool] = field(default=lambda: False)
    usage: Usage = field(default_factory=Usage)
    tools_called: list[tuple[str, str, str]] = field(default_factory=list)  # (tool, risk, status)

    def check_cancel(self) -> None:
        if self.is_cancelled():
            raise RunCancelled("run cancelled by request")

    def check_budget(self, extra_tokens: int = 0) -> None:
        if self.usage.total_tokens + extra_tokens > self.token_budget:
            raise BudgetExceeded(f"token budget of {self.token_budget} exceeded")

    def event(self, event_type: str, data: dict[str, Any]) -> None:
        self.emit(event_type, data)


@dataclass(frozen=True)
class AgentResult:
    output: dict[str, Any]
    grounded: bool = True
    notes: tuple[str, ...] = ()


def validate_result(result: AgentResult) -> None:
    """Structured-output validation: the public output shape is {answer, citations}."""
    if not isinstance(result.output.get("answer"), str):
        raise ValueError("agent output must include a string 'answer'")
    if not isinstance(result.output.get("citations"), list):
        raise ValueError("agent output must include a 'citations' list")

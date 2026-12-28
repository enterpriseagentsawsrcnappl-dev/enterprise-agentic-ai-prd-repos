"""Tool gateway: the only path from an agent to a tool.

Order of checks for every call (PRD-005, PRD-010, security baseline):
  1. registry lookup + tenant enablement
  2. argument validation against the declared JSON Schema
  3. policy decision (OPA, fail closed) recorded in policy_decisions
  4. approval gate for side-effecting risks (approved flag must come from a human decision)
  5. execution with a hard timeout
  6. output validation (schema + size) before the result reaches the model
  7. immutable invocation record, run events and audit entry
"""

from __future__ import annotations

import concurrent.futures as cf
import hashlib
import json
import time
from dataclasses import dataclass
from typing import Any

import jsonschema

from agentic.agent_sdk.contracts import RunContext
from agentic.core.db import Database
from agentic.core.errors import AppError
from agentic.governance.audit import AuditLog
from agentic.mcp.registry import ToolRegistry
from agentic.mcp.transports import transport_for
from agentic.core.observability.logging import get_logger
from agentic.core.observability.tracing import span
from agentic.policy.pdp import PolicyDecisionPoint, tool_policy_input

log = get_logger(__name__)
_POOL = cf.ThreadPoolExecutor(max_workers=8, thread_name_prefix="tool")
MAX_ARGUMENT_BYTES = 16 * 1024


@dataclass(frozen=True)
class ToolOutcome:
    tool: str
    status: str  # succeeded | denied | failed | approval_required
    output: dict[str, Any] | None
    policy_decision: dict[str, Any]
    duration_ms: float
    error_code: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "status": self.status,
            "output": self.output,
            "policy_decision": self.policy_decision,
            "duration_ms": round(self.duration_ms, 2),
            "error_code": self.error_code,
        }


def _digest(payload: Any) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


class ToolGateway:
    def __init__(self, db: Database, registry: ToolRegistry, pdp: PolicyDecisionPoint, audit: AuditLog) -> None:
        self._db = db
        self._registry = registry
        self._pdp = pdp
        self._audit = audit

    @property
    def registry(self) -> ToolRegistry:
        return self._registry

    def discover(self, ctx: RunContext, tool_names: tuple[str, ...]) -> list[dict[str, Any]]:
        """Tools an agent may see: enabled, in its configuration, and allowed by policy."""
        visible = []
        for tool in self._registry.effective(ctx.tenant_id):
            if tool["name"] not in tool_names or not tool["enabled"]:
                continue
            decision = self._pdp.decide(self._policy_input(ctx, "tool.discover", tool))
            if decision.allow:
                visible.append({k: tool[k] for k in ("name", "version", "risk", "description")})
        return visible

    def invoke(
        self,
        ctx: RunContext,
        tool_name: str,
        arguments: dict[str, Any],
        *,
        approved: bool = False,
        resource: str = "tool",
    ) -> ToolOutcome:
        started = time.perf_counter()
        tool = self._registry.get(ctx.tenant_id, tool_name)
        args_digest = _digest(arguments)
        ctx.event("tool.call.requested", {"tool": tool_name, "version": tool["version"], "risk": tool["risk"],
                                          "input_digest": args_digest})

        if not tool["enabled"]:
            return self._finish(ctx, tool, "denied", None, {"decision": "deny", "reasons": ["tool_disabled"],
                                                           "policy_version": "n/a", "source": "registry"},
                                started, args_digest, None)

        self._validate_arguments(tool, arguments)

        with span("policy.decision", **{"policy.action": "tool.invoke", "tool.name": tool_name}):
            decision = self._pdp.decide(self._policy_input(ctx, "tool.invoke", tool, approved=approved))
        decision_id = self._record_decision(ctx, "tool.invoke", tool_name, decision.as_dict())
        ctx.event("policy.decision", {"tool": tool_name, "decision": decision.decision,
                                      "reasons": list(decision.reasons),
                                      "policy_version": decision.policy_version, "decision_id": decision_id})

        if not decision.allow:
            if set(decision.reasons) <= {"approval_required"} and decision.reasons:
                return self._finish(ctx, tool, "approval_required", None, decision.as_dict(), started,
                                    args_digest, decision_id)
            return self._finish(ctx, tool, "denied", None, decision.as_dict(), started, args_digest, decision_id)

        output = self._execute(ctx, tool, arguments)
        if isinstance(output, ToolOutcome):  # timeout, failure or invalid output: recorded as failed
            return self._finish(ctx, tool, "failed", None, decision.as_dict(), started, args_digest,
                                decision_id, error_code=output.error_code)
        return self._finish(ctx, tool, "succeeded", output, decision.as_dict(), started, args_digest, decision_id)

    def _execute(self, ctx: RunContext, tool: dict[str, Any], arguments: dict[str, Any]) -> Any:
        context = {"tenant_id": ctx.tenant_id, "user_id": ctx.actor_id, "roles": list(ctx.roles),
                   "run_id": ctx.run_id}
        transport = transport_for(tool)
        ctx.usage.tool_calls += 1
        timeout = tool["timeout_ms"] / 1000
        future = _POOL.submit(transport.call, tool, arguments, context)
        try:
            with span("tool.call", **{"tool.name": tool["name"], "tool.risk": tool["risk"]}):
                output = future.result(timeout=timeout)
        except cf.TimeoutError:
            future.cancel()
            log.warning("tool %s exceeded timeout", tool["name"])
            return ToolOutcome(tool["name"], "failed", None, {"decision": "allow", "reasons": [],
                                                              "policy_version": "n/a", "source": "opa"},
                               timeout * 1000, error_code="TOOL_TIMEOUT")
        except Exception as exc:  # tool failure: never leak the exception text to the model
            log.warning("tool %s failed: %s", tool["name"], type(exc).__name__)
            return ToolOutcome(tool["name"], "failed", None, {"decision": "allow", "reasons": [],
                                                              "policy_version": "n/a", "source": "opa"},
                               0.0, error_code="TOOL_FAILED")
        return self._validate_output(tool, output)

    def _validate_output(self, tool: dict[str, Any], output: Any) -> Any:
        encoded = json.dumps(output, default=str)
        if len(encoded.encode()) > tool["max_output_bytes"]:
            return ToolOutcome(tool["name"], "failed", None, {"decision": "allow", "reasons": [],
                                                              "policy_version": "n/a", "source": "opa"},
                               0.0, error_code="TOOL_OUTPUT_TOO_LARGE")
        try:
            jsonschema.validate(json.loads(encoded), tool["output_schema"])
        except jsonschema.ValidationError:
            return ToolOutcome(tool["name"], "failed", None, {"decision": "allow", "reasons": [],
                                                              "policy_version": "n/a", "source": "opa"},
                               0.0, error_code="TOOL_OUTPUT_INVALID")
        return json.loads(encoded)

    def _validate_arguments(self, tool: dict[str, Any], arguments: dict[str, Any]) -> None:
        if len(json.dumps(arguments, default=str).encode()) > MAX_ARGUMENT_BYTES:
            raise AppError(413, "PAYLOAD_TOO_LARGE", "Tool arguments exceed the size limit")
        try:
            jsonschema.validate(arguments, tool["input_schema"])
        except jsonschema.ValidationError as exc:
            raise AppError(400, "SCHEMA_INVALID", f"Arguments do not match {tool['name']} schema",
                           {"path": list(exc.absolute_path), "message": exc.message[:200]}) from exc

    def _policy_input(self, ctx: RunContext, action: str, tool: dict[str, Any], approved: bool = False) -> dict[str, Any]:
        return tool_policy_input(
            action=action,
            tenant_id=ctx.tenant_id,
            user_id=ctx.actor_id,
            roles=ctx.roles,
            permissions=ctx.permissions,
            allowed_classifications=ctx.allowed_classifications,
            tool=tool,
            approved=approved,
        )

    def _record_decision(self, ctx: RunContext, action: str, resource: str, decision: dict[str, Any]) -> str:
        row = self._db.fetch_one(
            """
            INSERT INTO policy_decisions (tenant_id, subject, action, resource, decision, policy_version, reason)
            VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
            RETURNING id
            """,
            (ctx.tenant_id, ctx.actor_id, action, resource, decision["decision"], decision["policy_version"],
             json.dumps({"reasons": decision["reasons"], "source": decision["source"]})),
        )
        return str(row["id"])

    def _finish(
        self,
        ctx: RunContext,
        tool: dict[str, Any],
        status: str,
        output: Any,
        decision: dict[str, Any],
        started: float,
        args_digest: str,
        decision_id: str | None,
        error_code: str | None = None,
    ) -> ToolOutcome:
        duration_ms = (time.perf_counter() - started) * 1000
        output_digest = _digest(output) if output is not None else None
        self._db.execute(
            """
            INSERT INTO tool_invocations
              (tenant_id, run_id, tool_name, tool_version, status, input_digest, output_digest,
               policy_decision_id, completed_at, duration_ms, actor_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, now(), %s, %s)
            """,
            (ctx.tenant_id, ctx.run_id, tool["name"], tool["version"], status, args_digest, output_digest,
             decision_id, int(duration_ms), ctx.actor_id),
        )
        ctx.event("tool.call.completed", {"tool": tool["name"], "status": status,
                                          "duration_ms": round(duration_ms, 2),
                                          "output_digest": output_digest})
        self._audit.record(
            tenant_id=ctx.tenant_id, actor_id=ctx.actor_id, action=f"tool.{status}",
            resource_type="tool", resource_id=tool["name"], trace_id=ctx.trace_id,
            event={"version": tool["version"], "risk": tool["risk"], "run_id": ctx.run_id,
                   "decision": decision.get("decision"), "reasons": decision.get("reasons", [])},
        )
        if status == "failed" and error_code is None:
            error_code = "TOOL_FAILED"
        ctx.tools_called.append((tool["name"], tool["risk"], status))
        return ToolOutcome(
            tool=tool["name"], status=status, output=output if status == "succeeded" else None,
            policy_decision=decision, duration_ms=duration_ms, error_code=error_code,
        )

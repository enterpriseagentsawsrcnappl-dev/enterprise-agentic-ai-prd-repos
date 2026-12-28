"""Agent runtime (PRD-002, PRD-003): executes runs, pauses for approval, resumes, cancels.

Each run executes on a bounded worker pool (per-process concurrency limit) with LangGraph
checkpoints stored in PostgreSQL. Because the checkpoint lives in the database, a waiting
run survives an API restart: the approval endpoint resumes it from the saved thread.

Run state machine:
  queued -> running -> succeeded | failed | cancelled
                    -> waiting_approval -> running (after a decision) -> ...
"""

from __future__ import annotations

import concurrent.futures as cf
import json
from typing import Any

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command

from agentic.agent_sdk.contracts import AgentSpec, BudgetExceeded, RunCancelled, RunContext
from agentic.agent_sdk.events import TERMINAL_STATUSES, EventStore
from agentic.agents.common import AgentDeps
from agentic.agents.registry import TEMPLATES
from agentic.runtime.strands_adapter import run_knowledge_with_strands
from agentic.core.config import Settings
from agentic.core.db import Database
from agentic.core.errors import AppError
from agentic.core.observability.logging import get_logger
from agentic.core.observability.tracing import span
from agentic.identity.rbac import allowed_classifications, permissions_for

log = get_logger(__name__)


class AgentRuntime:
    def __init__(self, *, db: Database, settings: Settings, deps: AgentDeps, events: EventStore) -> None:
        self._db = db
        self._settings = settings
        self._deps = deps
        self._events = events
        self._pool = cf.ThreadPoolExecutor(max_workers=settings.worker_threads, thread_name_prefix="run")
        self._futures: dict[str, cf.Future[Any]] = {}

    # ---- public API used by routes ----------------------------------------
    def submit(self, run_id: str) -> None:
        self._futures[run_id] = self._pool.submit(self._safe_execute, run_id, None)

    def resume(self, run_id: str, decision: dict[str, Any]) -> None:
        self._futures[run_id] = self._pool.submit(self._safe_execute, run_id, decision)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)

    # ---- execution ----------------------------------------------------------
    def _safe_execute(self, run_id: str, resume: dict[str, Any] | None) -> None:
        try:
            self._execute(run_id, resume)
        except Exception:  # noqa: BLE001 - the run is marked failed; details are logged, not returned
            log.exception("run %s crashed in the worker", run_id)
            self._set_terminal(run_id, "failed", "RUN_CRASHED", None, None)

    def _load(self, run_id: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        run = self._db.fetch_one("SELECT * FROM agent_runs WHERE id = %s", (run_id,))
        if run is None:
            raise AppError(404, "NOT_FOUND", "Run not found")
        agent = self._db.fetch_one("SELECT * FROM agents WHERE id = %s", (run["agent_id"],))
        user = self._db.fetch_one("SELECT * FROM users WHERE id::text = %s", (run["created_by"],))
        if agent is None or user is None:
            raise AppError(500, "RUN_STATE_INVALID", "Run references a missing agent or user")
        return run, agent, user

    def _execute(self, run_id: str, resume: dict[str, Any] | None) -> None:
        run, agent, user = self._load(run_id)
        if run["status"] in TERMINAL_STATUSES:
            return
        roles = list(user["roles"])
        tenant_id = str(run["tenant_id"])
        trace_id = run["trace_id"] or ""
        config_json = agent["configuration"] or {}
        spec = AgentSpec(
            name=agent["name"],
            template=agent["template"],
            framework=agent["framework"],
            system_prompt=config_json.get("system_prompt", ""),
            tools=tuple(config_json.get("tools", [])),
            max_steps=int(config_json.get("max_steps", self._settings.max_steps)),
            token_budget=int(config_json.get("token_budget", 20000)),
            memory_enabled=bool(config_json.get("memory_enabled", True)),
        )
        ctx = RunContext(
            tenant_id=tenant_id,
            actor_id=str(user["id"]),
            roles=tuple(roles),
            permissions=permissions_for(roles),
            allowed_classifications=tuple(allowed_classifications(roles)),
            trace_id=trace_id,
            run_id=run_id,
            agent_id=str(agent["id"]),
            agent_name=agent["name"],
            agent_version=agent["version"],
            principal_id=run["principal_id"] or str(user["id"]),
            token_budget=min(spec.token_budget, self._tenant_token_budget(tenant_id)),
            emit=lambda t, d: self._events.emit(tenant_id=tenant_id, run_id=run_id, trace_id=trace_id,
                                                event_type=t, data=d),
            is_cancelled=lambda: self._cancel_requested(run_id),
        )
        input_payload = run["input"] or {}
        question = str(input_payload.get("message", ""))
        collection_ids = [str(c) for c in input_payload.get("collection_ids", [])] or list(
            config_json.get("knowledge_collection_ids", [])
        )
        if not collection_ids:
            collection_ids = [str(r["id"]) for r in self._db.fetch_all(
                "SELECT id FROM knowledge_collections WHERE tenant_id = %s ORDER BY created_at LIMIT 1", (tenant_id,))]

        self._db.execute("UPDATE agent_runs SET status = 'running', started_at = COALESCE(started_at, now()), "
                         "updated_at = now() WHERE id = %s", (run_id,))
        if resume is None:
            ctx.event("run.started", {"agent": agent["name"], "framework": agent["framework"],
                                      "template": agent["template"], "agent_version": agent["version"]})

        try:
            with span("agent.run", **{"agent.name": agent["name"], "agent.framework": agent["framework"],
                                      "run.id": run_id, "tenant.id": tenant_id}):
                if agent["framework"] == "strands":
                    output = self._run_strands(ctx, spec, question, collection_ids)
                else:
                    output = self._run_langgraph(ctx, spec, agent["template"], question, collection_ids, run_id, resume)
                    if output is None:  # paused at an approval gate; status already set by the gate
                        self._persist_usage(run_id, ctx)
                        return
            self._persist_usage(run_id, ctx)
            self._set_terminal(run_id, "succeeded", None, output, ctx)
        except RunCancelled:
            self._persist_usage(run_id, ctx)
            self._set_terminal(run_id, "cancelled", "RUN_CANCELLED", None, ctx)
        except BudgetExceeded:
            self._persist_usage(run_id, ctx)
            self._set_terminal(run_id, "failed", "BUDGET_EXCEEDED", None, ctx)
        except AppError as exc:
            self._persist_usage(run_id, ctx)
            self._set_terminal(run_id, "failed", exc.code, None, ctx)

    def _run_langgraph(self, ctx: RunContext, spec: AgentSpec, template: str, question: str,
                       collection_ids: list[str], run_id: str, resume: dict[str, Any] | None) -> dict[str, Any] | None:
        module = TEMPLATES[template]
        with PostgresSaver.from_conn_string(self._settings.database_url) as checkpointer:
            checkpointer.setup()
            graph = module.build_graph(ctx, self._deps, spec, collection_ids, checkpointer)
            config = {"configurable": {"thread_id": run_id}, "recursion_limit": max(10, spec.max_steps * 4)}
            if resume is None:
                graph.invoke({"question": question, "message": question}, config)
            else:
                graph.invoke(Command(resume=resume), config)
            snapshot = graph.get_state(config)
            if snapshot.next:
                return None
            return dict(snapshot.values)["output"]

    def _run_strands(self, ctx: RunContext, spec: AgentSpec, question: str, collection_ids: list[str]) -> dict[str, Any]:
        if spec.template != "knowledge":
            raise AppError(422, "FRAMEWORK_TEMPLATE_UNSUPPORTED", "Strands supports the knowledge template only")
        if not collection_ids:
            raise AppError(422, "NO_COLLECTION", "No knowledge collection is available for this run")
        return run_knowledge_with_strands(settings=self._settings, ctx=ctx, deps=self._deps, spec=spec,
                                          question=question, collection_id=collection_ids[0])

    # ---- state helpers ------------------------------------------------------
    def _cancel_requested(self, run_id: str) -> bool:
        row = self._db.fetch_one("SELECT cancel_requested FROM agent_runs WHERE id = %s", (run_id,))
        return bool(row and row["cancel_requested"])

    def _tenant_token_budget(self, tenant_id: str) -> int:
        row = self._db.fetch_one("SELECT max_tokens_per_run FROM tenant_settings WHERE tenant_id = %s", (tenant_id,))
        return int(row["max_tokens_per_run"]) if row else 20000

    def _persist_usage(self, run_id: str, ctx: RunContext) -> None:
        self._db.execute("UPDATE agent_runs SET usage = %s::jsonb, updated_at = now() WHERE id = %s",
                         (json.dumps(ctx.usage.as_dict()), run_id))

    def _set_terminal(self, run_id: str, status: str, error_code: str | None,
                      output: dict[str, Any] | None, ctx: RunContext | None) -> None:
        self._db.execute(
            """
            UPDATE agent_runs
            SET status = %s, error_code = %s, output = %s::jsonb, completed_at = now(), updated_at = now()
            WHERE id = %s
            """,
            (status, error_code, json.dumps(output, default=str) if output is not None else None, run_id),
        )
        run = self._db.fetch_one("SELECT tenant_id, trace_id FROM agent_runs WHERE id = %s", (run_id,))
        if run is None:
            return
        event_type = {"succeeded": "run.succeeded", "failed": "run.failed", "cancelled": "run.cancelled"}[status]
        data: dict[str, Any] = {"status": status}
        if error_code:
            data["error_code"] = error_code
        if output is not None:
            data["output"] = output
        if ctx is not None:
            data["usage"] = ctx.usage.as_dict()
        self._events.emit(tenant_id=str(run["tenant_id"]), run_id=run_id, trace_id=run["trace_id"] or "",
                          event_type=event_type, data=data)


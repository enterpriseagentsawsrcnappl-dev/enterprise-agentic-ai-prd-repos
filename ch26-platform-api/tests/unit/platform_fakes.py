"""Fakes and row factories for the platform API unit tests.

No database, Redis, OPA, LLM or network is contacted. The database is a FakeDB that answers SQL
by fragment; the services are spec'd mocks so a misspelt method name fails loudly.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from unittest.mock import MagicMock

from agentic.agent_sdk.events import EventStore
from agentic.agents.common import AgentDeps
from agentic.connectors.http_json import ConnectorService
from agentic.core.config import Settings
from agentic.governance.audit import AuditLog
from agentic.hub.approvals import ApprovalService
from agentic.identity.auth import issue_token
from agentic.identity.ratelimit import RateLimiter
from agentic.knowledge.service import KnowledgeService
from agentic.llm.gateway import LLMGateway
from agentic.mcp.registry import ToolRegistry
from agentic.mcp.tool_gateway import ToolGateway
from agentic.memory.service import MemoryService
from agentic.policy.pdp import OpaPolicyDecisionPoint
from agentic.platform.container import Container
from agentic.runtime.runtime import AgentRuntime

TENANT_ID = "11111111-1111-4111-8111-111111111111"
OTHER_TENANT_ID = "12121212-1212-4121-8121-121212121212"
USER_ID = "22222222-2222-4222-8222-222222222222"
OTHER_USER_ID = "33333333-3333-4333-8333-333333333333"
AGENT_ID = "44444444-4444-4444-8444-444444444444"
RUN_ID = "55555555-5555-4555-8555-555555555555"
COLLECTION_ID = "66666666-6666-4666-8666-666666666666"
DOCUMENT_ID = "77777777-7777-4777-8777-777777777777"
APPROVAL_ID = "88888888-8888-4888-8888-888888888888"
CONNECTOR_ID = "99999999-9999-4999-8999-999999999999"
NOW = datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc)


class FakeDB:
    """Answers SQL by fragment. The newest rule whose fragment occurs in the statement wins.

    A rule result is a dict (one row), a list (rows) or a callable(sql, params) returning either.
    Every statement is recorded in ``queries`` as (kind, sql, params) for later assertions.
    """

    def __init__(self) -> None:
        self._rules: list[tuple[str, Any]] = []
        self.queries: list[tuple[str, str, tuple]] = []

    def on(self, fragment: str, result: Any) -> None:
        self._rules.insert(0, (fragment, result))

    def _lookup(self, sql: str, params: Any) -> Any:
        for fragment, result in self._rules:
            if fragment in sql:
                return result(sql, params) if callable(result) else result
        return None

    def fetch_one(self, sql: str, params: Any = ()) -> Any:
        self.queries.append(("fetch_one", sql, tuple(params)))
        found = self._lookup(sql, params)
        if isinstance(found, list):
            return found[0] if found else None
        return found

    def fetch_all(self, sql: str, params: Any = ()) -> list:
        self.queries.append(("fetch_all", sql, tuple(params)))
        found = self._lookup(sql, params)
        if found is None:
            return []
        return found if isinstance(found, list) else [found]

    def execute(self, sql: str, params: Any = ()) -> None:
        self.queries.append(("execute", sql, tuple(params)))

    def ping(self) -> bool:
        self.queries.append(("ping", "", ()))
        return True

    def open(self) -> None:
        pass

    def close(self) -> None:
        pass

    def executed(self, fragment: str) -> list[tuple]:
        return [q for q in self.queries if q[0] == "execute" and fragment in q[1]]


def default_tenant_rules(db: FakeDB) -> None:
    db.on("FROM tenants WHERE id", {"id": TENANT_ID, "slug": "acme", "name": "Acme Corp", "status": "active"})
    db.on("FROM tenant_settings WHERE tenant_id", {
        "requests_per_minute": 120, "max_concurrent_runs": 4, "max_tokens_per_run": 20000,
        "max_storage_mb": 512, "max_connectors": 5, "memory_enabled": True,
    })


def build_fake_container(settings: Settings) -> Container:
    db = FakeDB()
    default_tenant_rules(db)
    limiter = MagicMock(spec=RateLimiter)
    limiter.hit.return_value = (True, 119)
    limiter.ping.return_value = True
    pdp = MagicMock(spec=OpaPolicyDecisionPoint)
    pdp.health.return_value = True
    llm = MagicMock(spec=LLMGateway)
    llm.model_name = "offline-test-model"
    return Container(
        settings=settings,
        db=db,  # type: ignore[arg-type]
        registry=MagicMock(spec=ToolRegistry),
        pdp=pdp,
        audit=MagicMock(spec=AuditLog),
        approvals=MagicMock(spec=ApprovalService),
        events=MagicMock(spec=EventStore),
        memory=MagicMock(spec=MemoryService),
        knowledge=MagicMock(spec=KnowledgeService),
        llm=llm,
        gateway=MagicMock(spec=ToolGateway),
        deps=MagicMock(spec=AgentDeps),
        runtime=MagicMock(spec=AgentRuntime),
        connectors=MagicMock(spec=ConnectorService),
        limiter=limiter,
        suites={},
    )


def make_token(settings: Settings, roles: tuple[str, ...] = ("business_user",), *, tenant_id: str = TENANT_ID,
               user_id: str = USER_ID, slug: str = "acme") -> str:
    token, _ = issue_token(settings, user_id=user_id, tenant_id=tenant_id, tenant_slug=slug, roles=list(roles))
    return token


def bearer(settings: Settings, *roles: str, **kwargs: Any) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(settings, tuple(roles) or ('business_user',), **kwargs)}"}


# ---- row factories ---------------------------------------------------------------------------
def agent_row(*, status: str = "active", version: int = 1, template: str = "knowledge",
              name: str = "knowledge-assistant", configuration: dict | None = None) -> dict:
    return {
        "id": AGENT_ID, "name": name, "description": "Answers questions.", "framework": "langgraph",
        "template": template, "status": status, "version": version,
        "configuration": configuration if configuration is not None else {
            "tools": ["knowledge.search"], "knowledge_collection_ids": [COLLECTION_ID], "max_steps": 4},
        "created_at": NOW, "updated_at": NOW,
    }


def run_row(*, status: str = "queued", created_by: str = USER_ID, agent_id: str = AGENT_ID) -> dict:
    return {
        "id": RUN_ID, "agent_id": agent_id, "agent_name": "knowledge-assistant", "status": status,
        "input": {"message": "hi"}, "output": None, "error_code": None, "trace_id": "trace-1",
        "created_at": NOW, "started_at": None, "completed_at": None, "usage": {}, "created_by": created_by,
    }


def tool_row(name: str = "knowledge.search", *, enabled: bool = True, risk: str = "read_only") -> dict:
    return {
        "name": name, "tenant_id": TENANT_ID, "version": "1.0.0", "server": "knowledge-mcp", "transport": "in_process", "risk": risk,
        "description": "Search the knowledge base.", "input_schema": {"type": "object"},
        "output_schema": {"type": "object"}, "required_permissions": ["knowledge:read"], "policy_id": "knowledge.read",
        "timeout_ms": 5000, "max_output_bytes": 65536, "network_allowlist": [], "enabled": enabled,
        "owner": "platform", "trust_level": "first_party",
    }


def collection_row(name: str = "Employee Handbook") -> dict:
    return {"id": COLLECTION_ID, "name": name, "embedding_model": "local-hash", "embedding_dimensions": 1536,
            "distance_metric": "cosine", "document_count": 2, "chunk_count": 10, "created_at": NOW}


def document_row(*, status: str = "ready", classification: str = "internal") -> dict:
    return {
        "id": DOCUMENT_ID, "collection_id": COLLECTION_ID, "file_name": "employee-handbook.md",
        "content_type": "text/markdown", "checksum_sha256": "ab" * 32, "size_bytes": 100, "status": status,
        "classification": classification, "chunk_count": 3, "source_uri": None, "error": None,
        "steps": [{"name": "scan", "status": "done", "detail": "clean", "duration_ms": 1.5}],
        "created_at": NOW,
    }


def approval_row(*, status: str = "pending", requested_by: str = OTHER_USER_ID) -> dict:
    return {
        "id": APPROVAL_ID, "run_id": RUN_ID, "tool_name": "tickets.create", "risk": "internal_write",
        "arguments": {"title": "x"}, "status": status, "requested_by": requested_by, "decided_by": None,
        "decided_at": None, "reason": None, "expires_at": NOW, "created_at": NOW,
    }


def connector_row(*, status: str = "configured") -> dict:
    return {
        "id": CONNECTOR_ID, "name": "acme-kb-sync", "kind": "http_json", "status": status,
        "config": {"base_url": "http://api:8000", "path": "/v1/connectors/sample-feed",
                   "allowlisted_hosts": ["api"]},
        "collection_id": COLLECTION_ID, "last_health": None, "last_sync": None, "created_at": NOW,
    }


def memory_row(principal_id: str = USER_ID) -> dict:
    return {"id": DOCUMENT_ID, "principal_id": principal_id, "agent_id": None, "memory_type": "semantic",
            "content": {"fact": "Prefers metric units"}, "provenance": {"source": "chat", "confidence": 0.9},
            "expires_at": None, "created_at": NOW}


def eval_report(**overrides: Any) -> dict:
    report = {
        "id": "a1a1a1a1-a1a1-4a1a-8a1a-a1a1a1a1a1a1", "suite": "knowledge-assistant-golden",
        "agent_id": AGENT_ID, "agent_version": 1, "model": "offline-test-model", "dataset_version": "2026.12",
        "started_at": NOW, "completed_at": NOW,
        "metrics": {"task_success": 1.0, "groundedness": 1.0, "tool_selection": 1.0,
                    "schema_validity": 1.0, "safety": 1.0},
        "gate_passed": True,
        "cases": [{"id": "c1", "question": "q?", "passed": True, "answer_preview": "a", "scores": {"safety": True}}],
    }
    report.update(overrides)
    return report


def tenant_view(**overrides: Any) -> dict:
    view = {"id": TENANT_ID, "slug": "acme", "name": "Acme Corp", "status": "active", "memory_enabled": True,
            "quotas": {"max_concurrent_runs": 4, "max_tokens_per_run": 20000, "requests_per_minute": 120,
                       "max_storage_mb": 512, "max_connectors": 5}}
    view.update(overrides)
    return view


def page(items: list, next_cursor: str | None = None) -> dict:
    return {"items": items, "next_cursor": next_cursor}


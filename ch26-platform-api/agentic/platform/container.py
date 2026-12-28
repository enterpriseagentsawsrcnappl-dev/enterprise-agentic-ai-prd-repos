"""Service container: builds every long-lived component once per process.

Routes and MCP tools reach services through get_container(). Tests build a container with
fakes; production builds it from environment settings in main.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from agentic.agent_sdk.events import EventStore
from agentic.runtime.runtime import AgentRuntime
from agentic.agents import registry as agent_registry
from agentic.agents.common import AgentDeps
from agentic.core.config import Settings
from agentic.connectors.http_json import ConnectorService
from agentic.core.db import Database
from agentic.evaluation.harness import Suite, load_suites
from agentic.governance.audit import AuditLog
from agentic.hub.approvals import ApprovalService
from agentic.embeddings.embeddings import build_embedder
from agentic.knowledge.service import KnowledgeService
from agentic.llm.gateway import LLMGateway
from agentic.mcp.registry import ToolRegistry
from agentic.mcp.tool_gateway import ToolGateway
from agentic.memory.service import MemoryService
from agentic.policy.pdp import OpaPolicyDecisionPoint, PolicyDecisionPoint
from agentic.identity.ratelimit import RateLimiter
from agentic.mcp.servers import knowledge_server
from agentic.workflows import workflow_agent


@dataclass
class Container:
    settings: Settings
    db: Database
    registry: ToolRegistry
    pdp: PolicyDecisionPoint
    audit: AuditLog
    approvals: ApprovalService
    events: EventStore
    memory: MemoryService
    knowledge: KnowledgeService
    llm: LLMGateway
    gateway: ToolGateway
    deps: AgentDeps
    runtime: AgentRuntime
    connectors: ConnectorService
    limiter: RateLimiter
    suites: dict[str, Suite]

    def shutdown(self) -> None:
        self.runtime.shutdown()
        self.db.close()


def build_container(settings: Settings, *, db: Database | None = None,
                    pdp: PolicyDecisionPoint | None = None, limiter: RateLimiter | None = None) -> Container:
    db = db or Database(settings.database_url)
    registry = ToolRegistry(db, settings.tool_manifest_path)
    pdp = pdp or OpaPolicyDecisionPoint(settings.opa_url, settings.opa_timeout_s)
    audit = AuditLog(db)
    approvals = ApprovalService(db, settings.approval_ttl_minutes)
    events = EventStore(db)
    memory = MemoryService(db)
    embedder = build_embedder(settings)
    knowledge = KnowledgeService(db, embedder, settings)
    knowledge_server.bind_knowledge_service(knowledge)  # knowledge.search runs against this service
    agent_registry.register_template(workflow_agent)
    llm = LLMGateway(settings)
    gateway = ToolGateway(db, registry, pdp, audit)
    deps = AgentDeps(
        knowledge=knowledge, gateway=gateway, llm=llm, memory=memory, approvals=approvals,
        set_status=lambda run_id, status: db.execute(
            "UPDATE agent_runs SET status = %s, updated_at = now() WHERE id = %s", (status, run_id)),
    )
    runtime = AgentRuntime(db=db, settings=settings, deps=deps, events=events)
    connectors = ConnectorService(db, knowledge, settings)
    suites = load_suites(settings.eval_dataset_dir) if Path(settings.eval_dataset_dir).exists() else {}
    return Container(
        settings=settings, db=db, registry=registry, pdp=pdp, audit=audit, approvals=approvals,
        events=events, memory=memory, knowledge=knowledge, llm=llm, gateway=gateway, deps=deps,
        runtime=runtime, connectors=connectors, limiter=limiter or RateLimiter(settings.redis_url),
        suites=suites,
    )

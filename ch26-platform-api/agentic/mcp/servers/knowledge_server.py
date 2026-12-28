"""Knowledge MCP server (server name: knowledge-mcp).

Exposes `knowledge.search` as an MCP tool built with the official MCP Python SDK (FastMCP).
Run standalone over stdio for an external MCP client:
    python -m agentic.mcp.servers.knowledge_server

Inside the platform the tool is executed in-process by agentic/mcp/transports.py, which
passes `context` (tenant, roles, clearance). `context` is set by the platform, never by the
model, so an agent cannot widen its own tenant or clearance (confused-deputy defence).

This repo does not import the platform. The host calls `bind_knowledge_service()` once at
start-up with any object that has `search(tenant_id, roles, collection_id, query, top_k)`
and returns `{"hits": [...]}`. Until then the tool refuses to run.
"""

from __future__ import annotations

from typing import Any, Protocol

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("knowledge-mcp")


class KnowledgeSearch(Protocol):
    def search(self, **kwargs: Any) -> dict[str, Any]: ...


_service: KnowledgeSearch | None = None


def bind_knowledge_service(service: KnowledgeSearch | None) -> None:
    """Set (or clear, with None) the knowledge service that `knowledge.search` calls."""
    global _service
    _service = service


@mcp.tool(name="knowledge.search")
def knowledge_search(
    collection_id: str,
    query: str,
    top_k: int = 5,
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Hybrid search over an approved knowledge collection (tenant and clearance enforced)."""
    if not context or "tenant_id" not in context:
        raise ValueError("knowledge.search requires platform context")
    if _service is None:
        raise RuntimeError("knowledge.search has no knowledge service bound; the host must call bind_knowledge_service()")
    result = _service.search(
        tenant_id=context["tenant_id"],
        roles=list(context.get("roles", [])),
        collection_id=collection_id,
        query=query,
        top_k=max(1, min(int(top_k), 10)),
    )
    return {"hits": result["hits"]}


if __name__ == "__main__":
    mcp.run()

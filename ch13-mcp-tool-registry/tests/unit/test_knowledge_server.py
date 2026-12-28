"""Unit tests for the knowledge MCP server function. The knowledge service is a fake bound by the host."""

from __future__ import annotations

import pytest

from agentic.mcp.servers import knowledge_server as ks


class FakeKnowledge:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def search(self, **kwargs):
        self.calls.append(kwargs)
        return {"hits": [{"chunk_id": "c1", "file_name": "handbook.md", "content": "x",
                          "citation": "handbook.md p1", "score": 0.9, "page": 1}]}


@pytest.fixture
def knowledge():
    fake = FakeKnowledge()
    ks.bind_knowledge_service(fake)
    yield fake
    ks.bind_knowledge_service(None)


CONTEXT = {"tenant_id": "tenant-a", "roles": ["analyst"]}
COLLECTION = "11111111-1111-1111-1111-111111111111"


def test_search_requires_platform_context(knowledge):
    with pytest.raises(ValueError, match="platform context"):
        ks.knowledge_search(COLLECTION, "vpn")
    with pytest.raises(ValueError, match="platform context"):
        ks.knowledge_search(COLLECTION, "vpn", context={"roles": []})
    assert knowledge.calls == []


def test_search_refuses_to_run_until_a_service_is_bound():
    ks.bind_knowledge_service(None)
    with pytest.raises(RuntimeError, match="no knowledge service bound"):
        ks.knowledge_search(COLLECTION, "vpn", context=CONTEXT)


def test_search_passes_tenant_roles_and_collection_and_returns_hits(knowledge):
    out = ks.knowledge_search(COLLECTION, "vpn policy", top_k=3, context=CONTEXT)

    assert out["hits"][0]["chunk_id"] == "c1"
    assert knowledge.calls == [{"tenant_id": "tenant-a", "roles": ["analyst"], "collection_id": COLLECTION,
                                "query": "vpn policy", "top_k": 3}]


@pytest.mark.parametrize("requested, expected", [(0, 1), (-5, 1), (4, 4), (99, 10)])
def test_top_k_is_clamped_between_one_and_ten(knowledge, requested, expected):
    ks.knowledge_search(COLLECTION, "q", top_k=requested, context=CONTEXT)
    assert knowledge.calls[-1]["top_k"] == expected


def test_missing_roles_default_to_none_clearance(knowledge):
    ks.knowledge_search(COLLECTION, "q", context={"tenant_id": "tenant-a"})
    assert knowledge.calls[-1]["roles"] == []

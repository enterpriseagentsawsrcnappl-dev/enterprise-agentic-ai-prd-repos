"""Knowledge collections, ingestion upload, tombstoning, hybrid search and embeddings (routes/knowledge.py)."""

from __future__ import annotations

from agentic.core.pagination import encode_cursor
from agentic.core.errors import AppError
from tests.unit.platform_fakes import COLLECTION_ID, DOCUMENT_ID, NOW, TENANT_ID, USER_ID, collection_row, document_row

COLLECTIONS = "/v1/knowledge/collections"
DOCS = f"{COLLECTIONS}/{COLLECTION_ID}/documents"


def _second_doc(**kwargs) -> dict:
    doc = document_row(**kwargs)
    return dict(doc, id="cccccccc-cccc-4ccc-8ccc-cccccccccccc", file_name="product-faq.md")


def test_list_collections_trims_to_limit(client, container, auth):
    container.knowledge.list_collections.return_value = [collection_row("A one"), collection_row("B two")]
    r = client.get(f"{COLLECTIONS}?limit=1", headers=auth("business_user"))
    assert r.status_code == 200
    body = r.json()
    assert [c["name"] for c in body["items"]] == ["A one"]
    assert body["next_cursor"] is None
    container.knowledge.list_collections.assert_called_once_with(TENANT_ID)


def test_list_collections_requires_knowledge_read(client, auth):
    assert client.get(COLLECTIONS, headers=auth("sre")).status_code == 403


def test_create_collection_returns_201(client, container, auth):
    container.knowledge.create_collection.return_value = collection_row("Policies")
    r = client.post(COLLECTIONS, headers=auth("agent_developer"), json={"name": "Policies"})
    assert r.status_code == 201
    assert r.json()["embedding_model"] == "local-hash"
    container.knowledge.create_collection.assert_called_once_with(TENANT_ID, "Policies")


def test_create_collection_rejects_short_name(client, auth):
    r = client.post(COLLECTIONS, headers=auth("agent_developer"), json={"name": "ab"})
    assert r.status_code == 422


def test_list_documents_paginates_with_cursor(client, container, auth):
    first, second = document_row(), _second_doc()
    container.knowledge.list_documents.return_value = [first, second]
    r = client.get(f"{DOCS}?limit=1", headers=auth("business_user"))
    body = r.json()
    assert [d["id"] for d in body["items"]] == [DOCUMENT_ID]
    assert body["next_cursor"] is not None

    r2 = client.get(f"{DOCS}?limit=1&cursor={body['next_cursor']}", headers=auth("business_user"))
    assert [d["file_name"] for d in r2.json()["items"]] == ["product-faq.md"]
    assert r2.json()["next_cursor"] is None
    container.knowledge.list_documents.assert_called_with(TENANT_ID, COLLECTION_ID)


def test_list_documents_cursor_past_the_end_yields_empty_page(client, container, auth):
    container.knowledge.list_documents.return_value = [document_row()]
    cursor = encode_cursor(NOW, "cccccccc-cccc-4ccc-8ccc-cccccccccccc")
    body = client.get(f"{DOCS}?cursor={cursor}", headers=auth("business_user")).json()
    assert body == {"items": [], "next_cursor": None}


def test_list_documents_rejects_non_uuid_collection(client, auth):
    assert client.get(f"{COLLECTIONS}/not-a-uuid/documents", headers=auth("business_user")).status_code == 422


def test_upload_document_returns_201_and_audits(client, container, auth):
    container.knowledge.ingest.return_value = (document_row(), True)
    files = {"file": ("handbook.md", b"# Hello", "text/markdown")}
    r = client.post(DOCS, headers=auth("agent_developer"), files=files)
    assert r.status_code == 201
    assert r.json()["status"] == "ready"
    kwargs = container.knowledge.ingest.call_args.kwargs
    assert kwargs["tenant_id"] == TENANT_ID and kwargs["actor_id"] == USER_ID
    assert kwargs["file_name"] == "handbook.md" and kwargs["data"] == b"# Hello"
    audit = container.audit.record.call_args.kwargs
    assert audit["action"] == "knowledge.document.ingested" and audit["event"]["created"] is True


def test_upload_identical_bytes_returns_existing_document_with_200(client, container, auth):
    container.knowledge.ingest.return_value = (document_row(), False)
    files = {"file": ("handbook.md", b"# Hello", "text/markdown")}
    r = client.post(DOCS, headers=auth("agent_developer"), files=files)
    assert r.status_code == 200
    assert r.json()["id"] == DOCUMENT_ID
    assert container.audit.record.call_args.kwargs["event"]["created"] is False


def test_upload_over_size_limit_is_413(client, container, auth, settings):
    files = {"file": ("big.txt", b"x" * (settings.max_upload_bytes + 1), "text/plain")}
    r = client.post(DOCS, headers=auth("agent_developer"), files=files)
    assert r.status_code == 413
    assert r.json()["code"] == "PAYLOAD_TOO_LARGE"
    assert r.json()["details"] == {"max_bytes": settings.max_upload_bytes}
    container.knowledge.ingest.assert_not_called()


def test_upload_surfaces_pipeline_rejection(client, container, auth):
    container.knowledge.ingest.side_effect = AppError(422, "SCAN_BLOCKED", "Upload blocked by scan")
    files = {"file": ("evil.txt", b"malware", "text/plain")}
    r = client.post(DOCS, headers=auth("agent_developer"), files=files)
    assert r.status_code == 422 and r.json()["code"] == "SCAN_BLOCKED"


def test_upload_requires_knowledge_write(client, auth):
    files = {"file": ("handbook.md", b"# Hello", "text/markdown")}
    assert client.post(DOCS, headers=auth("business_user"), files=files).status_code == 403


def test_delete_document_tombstones_and_audits(client, container, auth):
    container.knowledge.delete_document.return_value = document_row(status="deleted")
    r = client.delete(f"/v1/knowledge/documents/{DOCUMENT_ID}", headers=auth("agent_developer"))
    assert r.status_code == 200 and r.json()["status"] == "deleted"
    container.knowledge.delete_document.assert_called_once_with(TENANT_ID, USER_ID, DOCUMENT_ID)
    assert container.audit.record.call_args.kwargs["action"] == "knowledge.document.deleted"


def test_search_passes_filters_and_returns_hits(client, container, auth):
    hit = {"chunk_id": "dddddddd-dddd-4ddd-8ddd-dddddddddddd", "document_id": DOCUMENT_ID,
           "file_name": "employee-handbook.md", "chunk_index": 0, "page": None, "section": "PTO",
           "score": 0.9, "vector_score": 0.8, "lexical_score": 0.4, "content": "25 days", "citation": "handbook#0"}
    container.knowledge.search.return_value = {"query": "pto", "retrieval": "hybrid-rrf", "hits": [hit]}
    body = {"collection_id": COLLECTION_ID, "query": "pto", "top_k": 3,
            "filters": {"classification": "internal", "file_name": "employee-handbook.md"}}
    r = client.post("/v1/knowledge/search", headers=auth("business_user"), json=body)
    assert r.status_code == 200
    assert r.json()["hits"][0]["citation"] == "handbook#0"
    kwargs = container.knowledge.search.call_args.kwargs
    assert kwargs["roles"] == ["business_user"] and kwargs["top_k"] == 3
    assert kwargs["classification"] == "internal" and kwargs["file_name"] == "employee-handbook.md"


def test_search_without_filters_passes_none(client, container, auth):
    container.knowledge.search.return_value = {"query": "q", "retrieval": "hybrid-rrf", "hits": []}
    r = client.post("/v1/knowledge/search", headers=auth("business_user"),
                    json={"collection_id": COLLECTION_ID, "query": "q"})
    assert r.status_code == 200
    kwargs = container.knowledge.search.call_args.kwargs
    assert kwargs["classification"] is None and kwargs["file_name"] is None and kwargs["top_k"] == 5


def test_search_rejects_empty_query_and_oversized_top_k(client, auth):
    assert client.post("/v1/knowledge/search", headers=auth("business_user"),
                       json={"collection_id": COLLECTION_ID, "query": ""}).status_code == 422
    assert client.post("/v1/knowledge/search", headers=auth("business_user"),
                       json={"collection_id": COLLECTION_ID, "query": "x", "top_k": 21}).status_code == 422


def test_embeddings_return_vectors_from_service(client, container, auth):
    container.knowledge.embed_texts.return_value = {
        "model": "local-hash", "dimensions": 2, "items": [{"index": 0, "vector": [0.1, 0.9]}]}
    r = client.post("/v1/knowledge/embeddings", headers=auth("business_user"), json={"texts": ["hello"]})
    assert r.status_code == 200
    assert r.json()["items"] == [{"index": 0, "vector": [0.1, 0.9]}]
    container.knowledge.embed_texts.assert_called_once_with(["hello"])


def test_embeddings_enforce_batch_limit(client, auth):
    too_many = {"texts": ["t"] * 65}
    assert client.post("/v1/knowledge/embeddings", headers=auth("business_user"), json=too_many).status_code == 422
    assert client.post("/v1/knowledge/embeddings", headers=auth("business_user"), json={"texts": []}).status_code == 422

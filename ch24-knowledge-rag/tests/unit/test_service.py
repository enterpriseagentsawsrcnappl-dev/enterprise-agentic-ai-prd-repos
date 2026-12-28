"""KnowledgeService behaviour against an in-memory fake of agentic.core.db.Database.

No Postgres is contacted. The fake answers the specific SQL statements the service issues,
stores rows in dicts, and rolls back its chunk table when a transaction raises.
"""

from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from agentic.core.config import Settings
from agentic.core.errors import AppError
from agentic.embeddings.embeddings import LocalHashEmbedder
from agentic.knowledge.service import KnowledgeService, fuse_rrf, cosine

DIMS = 64
TEXT_MD = b"# Leave\n\nSixteen weeks of paid leave for staff.\n\n## Travel\n\nBook flights early."


class FakeCursor:
    def __init__(self, db):
        self._db = db

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def executemany(self, sql, rows):
        if self._db.fail_index:
            raise RuntimeError("simulated insert failure")
        for row in rows:
            (tenant, coll, doc, idx, content, section, page, classification, model, vector, meta) = row
            self._db.chunks.append({
                "id": str(uuid4()), "tenant_id": tenant, "collection_id": coll, "document_id": doc,
                "chunk_index": idx, "content": content, "section": section, "page": page,
                "classification": classification, "embedding_model": model, "embedding": vector,
                "metadata": meta,
            })


class FakeConn:
    def __init__(self, db):
        self._db = db

    def execute(self, sql, params=()):
        sql = " ".join(sql.split())
        if sql.startswith("DELETE FROM knowledge_chunks"):
            self._db.chunks = [c for c in self._db.chunks if c["document_id"] != params[0]]
        elif "SET status = 'deleted'" in sql:
            for doc in self._db.documents.values():
                if doc["id"] == params[0]:
                    doc.update(status="deleted", chunk_count=0)
        else:
            raise AssertionError(f"unexpected transactional SQL: {sql}")

    def cursor(self):
        return FakeCursor(self._db)


class FakeDB:
    def __init__(self):
        self.collections = {}
        self.documents = {}
        self.chunks = []
        self.fail_index = False
        self.vector_rows = []
        self.lexical_rows = []
        self.search_params = {}
        self._clock = 0
        self._race_armed = False
        self._conflict_next_insert = False

    def _tick(self):
        self._clock += 1
        return datetime(2026, 1, 1, tzinfo=timezone.utc).replace(second=self._clock % 60, minute=self._clock // 60)

    def simulate_race(self):
        self._race_armed = True

    def fetch_one(self, sql, params=()):
        sql = " ".join(sql.split())
        if sql.lstrip().startswith("INSERT INTO knowledge_collections"):
            tenant, name, model, dims = params
            if any(c["tenant_id"] == tenant and c["name"] == name for c in self.collections.values()):
                return None
            cid = str(uuid4())
            self.collections[cid] = {"id": cid, "tenant_id": tenant, "name": name, "embedding_model": model,
                                     "embedding_dimensions": dims, "distance_metric": "cosine",
                                     "created_at": self._tick()}
            return {"id": cid}
        if "INSERT INTO knowledge_documents" in sql:
            if self._conflict_next_insert:
                self._conflict_next_insert = False
                return None
            tenant, coll, fname, kind, checksum, size, source, actor = params
            doc = {"id": str(uuid4()), "tenant_id": tenant, "collection_id": coll, "file_name": fname,
                   "content_type": kind, "checksum_sha256": checksum, "size_bytes": size, "status": "processing",
                   "source_uri": source, "created_by": actor, "classification": None, "chunk_count": 0,
                   "steps": None, "error": None, "created_at": self._tick()}
            self.documents[doc["id"]] = doc
            return dict(doc)
        if "UPDATE knowledge_documents SET status = 'ready'" in sql:
            level, count, steps, doc_id = params
            doc = self.documents[doc_id]
            doc.update(status="ready", classification=level, chunk_count=count, steps=steps.obj)
            return dict(doc)
        if "checksum_sha256 = %s" in sql:
            if self._race_armed:  # another request wins the race between our lookup and our insert
                self._race_armed = False
                winner = {"id": str(uuid4()), "tenant_id": params[0], "collection_id": params[1],
                          "checksum_sha256": params[2], "status": "ready", "file_name": "winner.md",
                          "created_at": self._tick()}
                self.documents[winner["id"]] = winner
                self._conflict_next_insert = True
                return None
            for doc in self.documents.values():
                if (doc["tenant_id"], doc["collection_id"], doc["checksum_sha256"]) == params and doc["status"] != "deleted":
                    return dict(doc)
            return None
        if "WHERE tenant_id = %s AND id = %s" in sql:
            doc = self.documents.get(params[1])
            return dict(doc) if doc and doc["tenant_id"] == params[0] else None
        raise AssertionError(f"unexpected fetch_one SQL: {sql}")

    def fetch_all(self, sql, params=()):
        sql = " ".join(sql.split())
        if "FROM knowledge_collections c" in sql:
            rows = []
            for c in self.collections.values():
                if c["tenant_id"] != params[0]:
                    continue
                docs = [d for d in self.documents.values() if d["collection_id"] == c["id"] and d["status"] != "deleted"]
                chunks = [k for k in self.chunks if k["collection_id"] == c["id"]]
                rows.append({**c, "document_count": len(docs), "chunk_count": len(chunks)})
            return sorted(rows, key=lambda r: (r["created_at"], r["name"]))
        if "FROM knowledge_documents" in sql and "ORDER BY created_at DESC" in sql:
            rows = [dict(d) for d in self.documents.values()
                    if d["tenant_id"] == params[0] and d["collection_id"] == params[1]]
            return sorted(rows, key=lambda r: r["created_at"], reverse=True)
        if "vector_score" in sql:
            self.search_params["vector"] = (sql, dict(params))
            return list(self.vector_rows)
        if "lexical_score" in sql:
            self.search_params["lexical"] = (sql, dict(params))
            return list(self.lexical_rows)
        raise AssertionError(f"unexpected fetch_all SQL: {sql}")

    def execute(self, sql, params=()):
        sql = " ".join(sql.split())
        if "SET status = 'failed'" in sql:
            error, steps, doc_id = params
            doc = self.documents[doc_id]
            doc.update(status="failed", error=error, steps=steps.obj)
            return 1
        raise AssertionError(f"unexpected execute SQL: {sql}")

    @contextmanager
    def transaction(self):
        snapshot = list(self.chunks)
        try:
            yield FakeConn(self)
        except Exception:
            self.chunks = snapshot
            raise


@pytest.fixture
def db():
    return FakeDB()


@pytest.fixture
def svc(db):
    settings = Settings(embedding_dimensions=DIMS, max_upload_bytes=64 * 1024)
    return KnowledgeService(db, LocalHashEmbedder(DIMS), settings)


@pytest.fixture
def collection(svc):
    return svc.create_collection("tenant-a", "hr")["id"]


class BrokenEmbedder(LocalHashEmbedder):
    def embed_documents(self, texts):
        raise RuntimeError("provider down")


# ---- collections ---------------------------------------------------------

def test_create_collection_records_embedding_contract(svc):
    row = svc.create_collection("tenant-a", "hr")
    assert row["name"] == "hr"
    assert row["embedding_model"] == "local-hash-v1"
    assert row["embedding_dimensions"] == DIMS
    assert row["distance_metric"] == "cosine"
    assert row["document_count"] == 0 and row["chunk_count"] == 0


def test_create_collection_rejects_duplicate_name_within_tenant_only(svc):
    svc.create_collection("tenant-a", "hr")
    with pytest.raises(AppError) as exc:
        svc.create_collection("tenant-a", "hr")
    assert exc.value.status_code == 409
    assert svc.create_collection("tenant-b", "hr")["name"] == "hr"


def test_list_collections_is_tenant_scoped(svc):
    svc.create_collection("tenant-a", "hr")
    svc.create_collection("tenant-b", "legal")
    assert [c["name"] for c in svc.list_collections("tenant-a")] == ["hr"]


def test_get_collection_unknown_id_is_not_found(svc, collection):
    with pytest.raises(AppError) as exc:
        svc.get_collection("tenant-a", str(uuid4()))
    assert exc.value.status_code == 404
    with pytest.raises(AppError):
        svc.get_collection("tenant-b", collection)  # other tenant cannot see it


def test_list_documents_requires_collection_and_orders_newest_first(svc, collection):
    svc.ingest(tenant_id="tenant-a", actor_id="u", collection_id=collection, file_name="a.md", data=b"alpha text")
    svc.ingest(tenant_id="tenant-a", actor_id="u", collection_id=collection, file_name="b.md", data=b"beta text")
    names = [d["file_name"] for d in svc.list_documents("tenant-a", collection)]
    assert names == ["b.md", "a.md"]
    with pytest.raises(AppError):
        svc.list_documents("tenant-a", str(uuid4()))


def test_get_document_is_tenant_scoped(svc, collection):
    doc, _ = svc.ingest(tenant_id="tenant-a", actor_id="u", collection_id=collection, file_name="a.md", data=b"text")
    assert svc.get_document("tenant-a", str(doc["id"]))["file_name"] == "a.md"
    with pytest.raises(AppError) as exc:
        svc.get_document("tenant-b", str(doc["id"]))
    assert exc.value.status_code == 404
    with pytest.raises(AppError):
        svc.get_document("tenant-a", str(uuid4()))


# ---- ingestion -----------------------------------------------------------

def test_ingest_markdown_runs_every_pipeline_step(svc, db, collection):
    doc, created = svc.ingest(tenant_id="tenant-a", actor_id="user-7", collection_id=collection,
                              file_name="leave.md", data=TEXT_MD, source_uri="s3://bucket/leave.md")
    assert created is True
    assert doc["status"] == "ready"
    assert doc["classification"] == "public"
    assert doc["created_by"] == "user-7" and doc["source_uri"] == "s3://bucket/leave.md"
    assert doc["chunk_count"] == len([c for c in db.chunks if c["document_id"] == str(doc["id"])]) >= 1
    names = [s["name"] for s in doc["steps"]]
    assert names == ["scan", "parse", "normalize", "classify", "chunk", "embed", "index", "publish"]
    assert all(s["status"] == "done" for s in doc["steps"])
    assert doc["steps"][0]["detail"].startswith("type=text/markdown")


def test_ingest_stores_vectors_in_pgvector_literal_format(svc, db, collection):
    doc, _ = svc.ingest(tenant_id="tenant-a", actor_id="u", collection_id=collection, file_name="a.md", data=TEXT_MD)
    stored = [c for c in db.chunks if c["document_id"] == str(doc["id"])]
    assert stored and all(c["embedding_model"] == "local-hash-v1" for c in stored)
    literal = stored[0]["embedding"]
    assert literal.startswith("[") and literal.endswith("]")
    assert len(literal[1:-1].split(",")) == DIMS


def test_ingest_same_bytes_again_is_idempotent(svc, db, collection):
    first, created_first = svc.ingest(tenant_id="tenant-a", actor_id="u", collection_id=collection,
                                      file_name="a.md", data=TEXT_MD)
    second, created_second = svc.ingest(tenant_id="tenant-a", actor_id="u", collection_id=collection,
                                        file_name="copy.md", data=TEXT_MD)
    assert created_first is True and created_second is False
    assert second["id"] == first["id"]
    assert len(db.documents) == 1


def test_ingest_rejects_collection_with_different_dimensions(svc, db, collection):
    db.collections[collection]["embedding_dimensions"] = DIMS + 1
    with pytest.raises(AppError) as exc:
        svc.ingest(tenant_id="tenant-a", actor_id="u", collection_id=collection, file_name="a.md", data=TEXT_MD)
    assert exc.value.status_code == 422 and exc.value.code == "DIMENSION_MISMATCH"
    assert db.documents == {}


def test_ingest_rejects_oversized_upload_before_touching_storage(svc, db, collection):
    big = b"x" * (64 * 1024 + 1)
    with pytest.raises(AppError) as exc:
        svc.ingest(tenant_id="tenant-a", actor_id="u", collection_id=collection, file_name="a.md", data=big)
    assert exc.value.status_code == 413
    assert exc.value.details == {"max_bytes": 64 * 1024}
    assert db.documents == {}


def test_ingest_unsupported_type_fails_at_scan_without_creating_document(svc, db, collection):
    with pytest.raises(AppError) as exc:
        svc.ingest(tenant_id="tenant-a", actor_id="u", collection_id=collection, file_name="run.exe", data=b"MZ")
    assert exc.value.status_code == 415
    assert db.documents == {}


def test_ingest_whitespace_only_document_is_marked_failed_at_parse(svc, db, collection):
    with pytest.raises(AppError) as exc:
        svc.ingest(tenant_id="tenant-a", actor_id="u", collection_id=collection,
                   file_name="blank.md", data=b"   \n\n  ")
    assert exc.value.code == "INGESTION_FAILED"
    doc = next(iter(db.documents.values()))
    assert doc["status"] == "failed"
    assert doc["error"] == "No extractable text was found in the document"
    failed = [s for s in doc["steps"] if s["status"] == "failed"]
    assert failed and failed[0]["name"] == "parse"


def test_ingest_unexpected_embedder_error_is_wrapped_and_recorded(db, collection):
    settings = Settings(embedding_dimensions=DIMS, max_upload_bytes=64 * 1024)
    svc = KnowledgeService(db, BrokenEmbedder(DIMS), settings)
    with pytest.raises(AppError) as exc:
        svc.ingest(tenant_id="tenant-a", actor_id="u", collection_id=collection, file_name="a.md", data=TEXT_MD)
    assert exc.value.status_code == 422 and exc.value.code == "INGESTION_FAILED"
    assert isinstance(exc.value.__cause__, RuntimeError)
    doc = next(iter(db.documents.values()))
    assert doc["status"] == "failed" and doc["error"] == "RuntimeError"
    assert [s["name"] for s in doc["steps"]][-1] == "embed"
    assert db.chunks == []


def test_failed_index_rolls_back_chunks_and_marks_document_failed(svc, db, collection):
    db.fail_index = True
    with pytest.raises(AppError):
        svc.ingest(tenant_id="tenant-a", actor_id="u", collection_id=collection, file_name="a.md", data=TEXT_MD)
    assert db.chunks == []
    assert next(iter(db.documents.values()))["status"] == "failed"


def test_reindex_replaces_chunks_and_restores_them_when_insert_fails(svc, db, collection):
    doc, _ = svc.ingest(tenant_id="tenant-a", actor_id="u", collection_id=collection, file_name="a.md", data=TEXT_MD)
    before = [c["content"] for c in db.chunks if c["document_id"] == str(doc["id"])]
    vectors = svc.embed_texts(["replacement"])["items"]
    chunk = type("C", (), {"chunk_index": 0, "content": "replacement", "section": None, "page": None})()
    vec = [item["vector"] for item in vectors]  # one real embedding for the replacement chunk
    db.fail_index = True
    with pytest.raises(RuntimeError):
        svc._index("tenant-a", collection, str(doc["id"]), [chunk], vec, "public")
    assert [c["content"] for c in db.chunks if c["document_id"] == str(doc["id"])] == before
    db.fail_index = False
    svc._index("tenant-a", collection, str(doc["id"]), [chunk], vec, "public")
    assert [c["content"] for c in db.chunks if c["document_id"] == str(doc["id"])] == ["replacement"]


def test_ingest_classifies_pii_and_records_findings_in_steps(svc, collection):
    doc, _ = svc.ingest(tenant_id="tenant-a", actor_id="u", collection_id=collection, file_name="hr.txt",
                        data=b"Employee SSN 123-45-6789 on file.")
    assert doc["classification"] == "restricted"
    classify_step = next(s for s in doc["steps"] if s["name"] == "classify")
    assert "level=restricted" in classify_step["detail"]
    assert "pii:national_id" in classify_step["detail"]
    assert "123-45-6789" not in str(doc["steps"])  # matched values are never recorded


def test_ingest_html_document_goes_through_parser(svc, collection):
    doc, _ = svc.ingest(tenant_id="tenant-a", actor_id="u", collection_id=collection, file_name="runbook.html",
                        data=b"<html><h1>Sev1</h1><p>Page on-call within 15 minutes.</p></html>")
    assert doc["content_type"] == "text/html" and doc["status"] == "ready"


def test_concurrent_identical_upload_returns_winning_document(svc, db, collection):
    db.simulate_race()
    doc, created = svc.ingest(tenant_id="tenant-a", actor_id="u", collection_id=collection,
                              file_name="a.md", data=TEXT_MD)
    assert created is False
    assert doc["file_name"] == "winner.md"


def test_get_document_by_checksum_conflicts_when_nothing_matches(svc, collection):
    with pytest.raises(AppError) as exc:
        svc.get_document_by_checksum("tenant-a", collection, "0" * 64)
    assert exc.value.status_code == 409


def test_delete_document_tombstones_and_removes_chunks(svc, db, collection):
    doc, _ = svc.ingest(tenant_id="tenant-a", actor_id="u", collection_id=collection, file_name="a.md", data=TEXT_MD)
    other, _ = svc.ingest(tenant_id="tenant-a", actor_id="u", collection_id=collection,
                          file_name="b.md", data=b"other content")
    deleted = svc.delete_document("tenant-a", "u", str(doc["id"]))
    assert deleted["status"] == "deleted" and deleted["chunk_count"] == 0
    assert all(c["document_id"] != str(doc["id"]) for c in db.chunks)
    assert any(c["document_id"] == str(other["id"]) for c in db.chunks)
    listed = svc.list_collections("tenant-a")[0]
    assert listed["document_count"] == 1


def test_delete_unknown_document_is_not_found(svc, collection):
    with pytest.raises(AppError) as exc:
        svc.delete_document("tenant-a", "u", str(uuid4()))
    assert exc.value.status_code == 404


def test_deleted_document_can_be_uploaded_again(svc, collection):
    doc, _ = svc.ingest(tenant_id="tenant-a", actor_id="u", collection_id=collection, file_name="a.md", data=TEXT_MD)
    svc.delete_document("tenant-a", "u", str(doc["id"]))
    again, created = svc.ingest(tenant_id="tenant-a", actor_id="u", collection_id=collection,
                                file_name="a.md", data=TEXT_MD)
    assert created is True and again["id"] != doc["id"]


def test_embed_texts_returns_one_item_per_input(svc):
    out = svc.embed_texts(["one", "two"])
    assert out["model"] == "local-hash-v1"
    assert out["dimensions"] == DIMS
    assert [i["index"] for i in out["items"]] == [0, 1]
    assert all(len(i["vector"]) == DIMS for i in out["items"])


# ---- retrieval -----------------------------------------------------------

def _chunk_row(chunk_id, *, classification="internal", score=0.5, file_name="policy.md", page=None, section="Leave"):
    return {"chunk_id": chunk_id, "document_id": "doc-1", "file_name": file_name, "chunk_index": 0,
            "page": page, "section": section, "content": f"content {chunk_id}",
            "classification": classification, "vector_score": score}


def test_search_with_unknown_roles_is_limited_to_public_content(svc, db, collection):
    # allowed_classifications() never returns an empty list (public is always granted), so the
    # service's "no allowed classifications" early return is not reachable through search().
    db.vector_rows = [_chunk_row("c1", classification="public"), _chunk_row("c2", classification="internal")]
    svc.search(tenant_id="tenant-a", roles=["unknown-role"], collection_id=collection, query="leave")
    assert db.search_params["vector"][1]["allowed"] == ["public"]
    assert "c.classification = ANY(%(allowed)s)" in db.search_params["vector"][0]


def test_search_with_no_roles_still_queries_public_content(svc, db, collection):
    # Empty role list: clearance is still "public", so search runs (no early return) and filters to public.
    db.vector_rows = [_chunk_row("c1", classification="public")]
    result = svc.search(tenant_id="tenant-a", roles=[], collection_id=collection, query="leave")
    assert db.search_params["vector"][1]["allowed"] == ["public"]
    assert [h["chunk_id"] for h in result["hits"]] == ["c1"]


def test_search_applies_clearance_filter_and_fuses_both_retrievers(svc, db, collection):
    db.vector_rows = [_chunk_row("c1", score=0.9), _chunk_row("c2", score=0.4)]
    db.lexical_rows = [{**_chunk_row("c2"), "lexical_score": 2.5}, {**_chunk_row("c3"), "lexical_score": 1.0}]
    result = svc.search(tenant_id="tenant-a", roles=["business_user"], collection_id=collection,
                        query="paid leave", top_k=2)
    assert [h["chunk_id"] for h in result["hits"]] == ["c2", "c1"]
    top = result["hits"][0]
    assert top["vector_score"] == 0.4 and top["lexical_score"] == 2.5
    assert top["citation"] == "policy.md § Leave"
    vec_sql, vec_params = db.search_params["vector"]
    assert vec_params["allowed"] == ["public", "internal"]
    assert vec_params["tenant"] == "tenant-a" and vec_params["coll"] == collection
    assert vec_params["k"] == 20
    assert vec_params["qv"].startswith("[")
    lex_sql, lex_params = db.search_params["lexical"]
    assert lex_params["q"] == "paid leave"
    assert "websearch_to_tsquery" in lex_sql


def test_search_restricted_role_sees_confidential_chunks_in_allowed_list(svc, db, collection):
    svc.search(tenant_id="tenant-a", roles=["agent_developer"], collection_id=collection, query="q")
    assert db.search_params["vector"][1]["allowed"] == ["public", "internal", "confidential"]


def test_search_optional_filters_are_added_to_both_queries(svc, db, collection):
    svc.search(tenant_id="tenant-a", roles=["platform_admin"], collection_id=collection, query="q",
               top_k=10, classification="confidential", file_name="plan.md")
    for key in ("vector", "lexical"):
        sql, params = db.search_params[key]
        assert "c.classification = %(cls)s" in sql and "d.file_name = %(fname)s" in sql
        assert params["cls"] == "confidential" and params["fname"] == "plan.md"
    assert db.search_params["vector"][1]["k"] == 40


def test_search_unknown_collection_is_not_found(svc):
    with pytest.raises(AppError) as exc:
        svc.search(tenant_id="tenant-a", roles=["business_user"], collection_id=str(uuid4()), query="q")
    assert exc.value.status_code == 404


# ---- pure helpers --------------------------------------------------------

def test_fuse_rrf_prefers_chunks_found_by_both_retrievers():
    vec = [_chunk_row("A", score=0.8), _chunk_row("B", score=0.7)]
    lex = [{**_chunk_row("B"), "lexical_score": 3.0}, {**_chunk_row("C"), "lexical_score": 1.0}]
    hits = fuse_rrf(vec, lex, top_k=3)
    assert [h["chunk_id"] for h in hits] == ["B", "A", "C"]
    assert hits[0]["score"] == round(1 / 62 + 1 / 61, 6)
    assert hits[2]["vector_score"] == 0.0 and hits[1]["lexical_score"] == 0.0


def test_fuse_rrf_truncates_to_top_k():
    vec = [_chunk_row(f"c{i}") for i in range(5)]
    assert len(fuse_rrf(vec, [], top_k=2)) == 2


def test_fuse_rrf_fills_page_and_section_from_lexical_match_when_vector_row_lacks_them():
    vec = [_chunk_row("A", page=None, section=None)]
    lex = [{**_chunk_row("A", page=4, section="Travel"), "lexical_score": 1.2}]
    hit = fuse_rrf(vec, lex, top_k=1)[0]
    assert hit["page"] == 4 and hit["section"] == "Travel"
    assert hit["citation"] == "policy.md, p.4 § Travel"


def test_fuse_rrf_citation_omits_missing_page_and_section():
    hit = fuse_rrf([_chunk_row("A", page=None, section=None)], [], top_k=1)[0]
    assert hit["citation"] == "policy.md"


def test_fuse_rrf_handles_empty_inputs():
    assert fuse_rrf([], [], top_k=5) == []


def test_cosine_similarity_identical_orthogonal_and_zero_vectors():
    assert cosine([1.0, 2.0], [1.0, 2.0]) == pytest.approx(1.0)
    assert cosine([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
    assert cosine([0.0, 0.0], [1.0, 1.0]) == 0.0

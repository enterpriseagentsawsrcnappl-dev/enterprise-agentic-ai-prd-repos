"""Knowledge service: collections, the ingestion pipeline, tombstoning and hybrid retrieval.

Pipeline (PRD-006 section 3.2): upload -> scan -> parse -> normalize -> classify ->
chunk -> embed -> index -> publish. Each step is recorded in documents.steps so the
UI can animate progress and operators can see where a failure happened.

Idempotency: a document is identified by (tenant, collection, sha256). Re-uploading the
same bytes returns the live document. Re-processing deletes and re-inserts that
document's chunks in one transaction, so an interrupted run can simply be retried.
"""

from __future__ import annotations

import hashlib
import math
import time
from typing import Any

from langchain_core.embeddings import Embeddings
from psycopg.types.json import Jsonb

from agentic.core.config import Settings
from agentic.core.db import Database
from agentic.core.errors import AppError
from agentic.embeddings.embeddings import embedder_model_name, vector_literal
from agentic.knowledge.ingestion.parsers import Segment, parse, scan
from agentic.knowledge.ingestion.preprocess import chunk_segments, classify, normalize_segments
from agentic.core.observability.logging import get_logger
from agentic.identity.rbac import allowed_classifications

log = get_logger(__name__)

RRF_K = 60
STEP_NAMES = ("scan", "parse", "normalize", "classify", "chunk", "embed", "index", "publish")


def _citation(file_name: str, page: int | None, section: str | None) -> str:
    out = file_name
    if page is not None:
        out += f", p.{page}"
    if section:
        out += f" § {section}"
    return out


class KnowledgeService:
    def __init__(self, db: Database, embedder: Embeddings, settings: Settings) -> None:
        self.db = db
        self.embedder = embedder
        self.settings = settings

    # ---- collections -------------------------------------------------------
    def create_collection(self, tenant_id: str, name: str) -> dict[str, Any]:
        row = self.db.fetch_one(
            """
            INSERT INTO knowledge_collections (tenant_id, name, embedding_model, embedding_dimensions, distance_metric)
            VALUES (%s, %s, %s, %s, 'cosine')
            ON CONFLICT (tenant_id, name) DO NOTHING
            RETURNING id
            """,
            (tenant_id, name, embedder_model_name(self.embedder), self.settings.embedding_dimensions),
        )
        if row is None:
            raise AppError(409, "CONFLICT", f"A collection named '{name}' already exists")
        return self.get_collection(tenant_id, str(row["id"]))

    def list_collections(self, tenant_id: str) -> list[dict[str, Any]]:
        return self.db.fetch_all(
            """
            SELECT c.id, c.name, c.embedding_model, c.embedding_dimensions, c.distance_metric, c.created_at,
                   (SELECT count(*) FROM knowledge_documents d WHERE d.collection_id = c.id AND d.status <> 'deleted') AS document_count,
                   (SELECT count(*) FROM knowledge_chunks k WHERE k.collection_id = c.id) AS chunk_count
            FROM knowledge_collections c
            WHERE c.tenant_id = %s
            ORDER BY c.created_at, c.name
            """,
            (tenant_id,),
        )

    def get_collection(self, tenant_id: str, collection_id: str) -> dict[str, Any]:
        for row in self.list_collections(tenant_id):
            if str(row["id"]) == collection_id:
                return row
        raise AppError(404, "NOT_FOUND", "Collection not found")

    # ---- documents ---------------------------------------------------------
    def list_documents(self, tenant_id: str, collection_id: str) -> list[dict[str, Any]]:
        self.get_collection(tenant_id, collection_id)
        return self.db.fetch_all(
            """
            SELECT * FROM knowledge_documents
            WHERE tenant_id = %s AND collection_id = %s
            ORDER BY created_at DESC
            """,
            (tenant_id, collection_id),
        )

    def get_document(self, tenant_id: str, document_id: str) -> dict[str, Any]:
        row = self.db.fetch_one(
            "SELECT * FROM knowledge_documents WHERE tenant_id = %s AND id = %s", (tenant_id, document_id)
        )
        if row is None:
            raise AppError(404, "NOT_FOUND", "Document not found")
        return row

    def ingest(
        self,
        *,
        tenant_id: str,
        actor_id: str,
        collection_id: str,
        file_name: str,
        data: bytes,
        source_uri: str | None = None,
    ) -> tuple[dict[str, Any], bool]:
        """Run the full pipeline. Returns (document, created). created=False means an idempotent replay."""
        collection = self.get_collection(tenant_id, collection_id)
        if collection["embedding_dimensions"] != self.settings.embedding_dimensions:
            raise AppError(422, "DIMENSION_MISMATCH", "Collection dimensions do not match the embedding provider")
        if len(data) > self.settings.max_upload_bytes:
            raise AppError(413, "PAYLOAD_TOO_LARGE", "File exceeds the upload limit",
                           {"max_bytes": self.settings.max_upload_bytes})

        checksum = hashlib.sha256(data).hexdigest()
        existing = self.db.fetch_one(
            """
            SELECT * FROM knowledge_documents
            WHERE tenant_id = %s AND collection_id = %s AND checksum_sha256 = %s AND status <> 'deleted'
            """,
            (tenant_id, collection_id, checksum),
        )
        if existing is not None:
            return existing, False

        steps: list[dict[str, Any]] = []
        kind, scan_detail = self._timed(steps, "scan", lambda: scan(file_name, data))
        doc = self.db.fetch_one(
            """
            INSERT INTO knowledge_documents
              (tenant_id, collection_id, file_name, content_type, checksum_sha256, size_bytes, status, source_uri, created_by)
            VALUES (%s, %s, %s, %s, %s, %s, 'processing', %s, %s)
            ON CONFLICT (tenant_id, collection_id, checksum_sha256) WHERE status <> 'deleted' DO NOTHING
            RETURNING *
            """,
            (tenant_id, collection_id, file_name, kind, checksum, len(data), source_uri, actor_id),
        )
        if doc is None:  # lost a race with a concurrent identical upload
            return self.get_document_by_checksum(tenant_id, collection_id, checksum), False
        doc_id = str(doc["id"])
        steps[0]["detail"] = scan_detail
        try:
            segments: list[Segment] = self._timed(steps, "parse", lambda: parse(kind, data))
            if not segments:
                raise AppError(422, "INGESTION_FAILED", "No extractable text was found in the document")
            segments = self._timed(steps, "normalize", lambda: normalize_segments(segments))
            verdict = self._timed(steps, "classify", lambda: classify(segments))
            steps[-1]["detail"] = f"level={verdict.level}; findings={list(verdict.findings) or 'none'}"
            chunks = self._timed(steps, "chunk", lambda: chunk_segments(segments))
            steps[-1]["detail"] = f"{len(chunks)} chunks"
            vectors = self._timed(steps, "embed", lambda: self.embedder.embed_documents([c.content for c in chunks]))
            steps[-1]["detail"] = f"{len(vectors)} vectors, model={embedder_model_name(self.embedder)}"
            self._timed(steps, "index", lambda: self._index(tenant_id, collection_id, doc_id, chunks, vectors,
                                                             verdict.level))
            steps[-1]["detail"] = f"{len(chunks)} rows in knowledge_chunks (HNSW cosine)"
            self._timed(steps, "publish", lambda: None)
            steps[-1]["detail"] = "document status=ready"
            row = self.db.fetch_one(
                """
                UPDATE knowledge_documents
                SET status = 'ready', classification = %s, chunk_count = %s, steps = %s, updated_at = now()
                WHERE id = %s RETURNING *
                """,
                (verdict.level, len(chunks), Jsonb(steps), doc_id),
            )
            return row, True
        except AppError as exc:
            self._mark_failed(doc_id, steps, exc.message)
            raise
        except Exception as exc:  # noqa: BLE001 - recorded, then surfaced as a generic error
            log.exception("ingestion failed for document %s", doc_id)
            self._mark_failed(doc_id, steps, type(exc).__name__)
            raise AppError(422, "INGESTION_FAILED", "Document processing failed; see document steps") from exc

    def get_document_by_checksum(self, tenant_id: str, collection_id: str, checksum: str) -> dict[str, Any]:
        row = self.db.fetch_one(
            """SELECT * FROM knowledge_documents WHERE tenant_id = %s AND collection_id = %s
               AND checksum_sha256 = %s AND status <> 'deleted'""",
            (tenant_id, collection_id, checksum),
        )
        if row is None:
            raise AppError(409, "CONFLICT", "Concurrent upload conflict; retry")
        return row

    def _timed(self, steps: list[dict[str, Any]], name: str, fn):  # type: ignore[no-untyped-def]
        started = time.perf_counter()
        steps.append({"name": name, "status": "done", "detail": "", "duration_ms": 0})
        result = fn()
        steps[-1]["duration_ms"] = round((time.perf_counter() - started) * 1000, 2)
        return result

    def _mark_failed(self, doc_id: str, steps: list[dict[str, Any]], message: str) -> None:
        if steps and steps[-1]["status"] == "done":
            steps[-1]["status"] = "failed"
            steps[-1]["detail"] = message
        self.db.execute(
            "UPDATE knowledge_documents SET status = 'failed', error = %s, steps = %s, updated_at = now() WHERE id = %s",
            (message, Jsonb(steps), doc_id),
        )

    def _index(self, tenant_id: str, collection_id: str, doc_id: str, chunks, vectors, classification: str) -> None:  # type: ignore[no-untyped-def]
        model = embedder_model_name(self.embedder)
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM knowledge_chunks WHERE document_id = %s", (doc_id,))
            with conn.cursor() as cur:
                cur.executemany(
                    """
                    INSERT INTO knowledge_chunks
                      (tenant_id, collection_id, document_id, chunk_index, content, section, page,
                       classification, embedding_model, embedding, metadata)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::vector, %s)
                    """,
                    [
                        (tenant_id, collection_id, doc_id, c.chunk_index, c.content, c.section, c.page,
                         classification, model, vector_literal(v), Jsonb({"chars": len(c.content)}))
                        for c, v in zip(chunks, vectors)
                    ],
                )

    def delete_document(self, tenant_id: str, actor_id: str, document_id: str) -> dict[str, Any]:
        self.get_document(tenant_id, document_id)
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM knowledge_chunks WHERE document_id = %s", (document_id,))
            conn.execute(
                """UPDATE knowledge_documents SET status = 'deleted', chunk_count = 0, updated_at = now()
                   WHERE id = %s AND tenant_id = %s""",
                (document_id, tenant_id),
            )
        return self.get_document(tenant_id, document_id)

    # ---- retrieval ---------------------------------------------------------
    def embed_texts(self, texts: list[str]) -> dict[str, Any]:
        vectors = self.embedder.embed_documents(texts)
        return {
            "model": embedder_model_name(self.embedder),
            "dimensions": self.settings.embedding_dimensions,
            "items": [{"index": i, "vector": v} for i, v in enumerate(vectors)],
        }

    def search(
        self,
        *,
        tenant_id: str,
        roles: list[str],
        collection_id: str,
        query: str,
        top_k: int = 5,
        classification: str | None = None,
        file_name: str | None = None,
    ) -> dict[str, Any]:
        self.get_collection(tenant_id, collection_id)
        allowed = allowed_classifications(roles)
        params: dict[str, Any] = {
            "tenant": tenant_id,
            "coll": collection_id,
            "allowed": allowed,
            "k": max(top_k * 4, 20),
        }
        extra = ""
        if classification:
            extra += " AND c.classification = %(cls)s"
            params["cls"] = classification
        if file_name:
            extra += " AND d.file_name = %(fname)s"
            params["fname"] = file_name
        base = f"""
            SELECT c.id AS chunk_id, c.document_id, d.file_name, c.chunk_index, c.page, c.section, c.content, c.classification
            FROM knowledge_chunks c JOIN knowledge_documents d ON d.id = c.document_id
            WHERE c.tenant_id = %(tenant)s AND d.tenant_id = %(tenant)s
              AND c.collection_id = %(coll)s AND d.status = 'ready'
              AND c.classification = ANY(%(allowed)s){extra}
        """
        qvec = vector_literal(self.embedder.embed_query(query))
        params["qv"] = qvec
        vector_rows = self.db.fetch_all(
            base.replace("SELECT c.id AS chunk_id", "SELECT c.id AS chunk_id, 1 - (c.embedding <=> %(qv)s::vector) AS vector_score")
            + " ORDER BY c.embedding <=> %(qv)s::vector LIMIT %(k)s",
            params,
        )
        params["q"] = query
        lexical_rows = self.db.fetch_all(
            base.replace("SELECT c.id AS chunk_id", "SELECT c.id AS chunk_id, ts_rank_cd(c.content_tsv, websearch_to_tsquery('english', %(q)s)) AS lexical_score")
            + " AND c.content_tsv @@ websearch_to_tsquery('english', %(q)s)"
            + " ORDER BY lexical_score DESC LIMIT %(k)s",
            params,
        )
        return {"query": query, "retrieval": "hybrid-rrf", "hits": fuse_rrf(vector_rows, lexical_rows, top_k)}


def fuse_rrf(vector_rows: list[dict[str, Any]], lexical_rows: list[dict[str, Any]], top_k: int) -> list[dict[str, Any]]:
    """Reciprocal rank fusion: score = sum(1 / (k + rank)) over the retrievers that returned the chunk."""
    merged: dict[str, dict[str, Any]] = {}
    for rank, row in enumerate(vector_rows, start=1):
        entry = merged.setdefault(str(row["chunk_id"]), {**row, "vector_score": 0.0, "lexical_score": 0.0, "_rrf": 0.0})
        entry["vector_score"] = float(row["vector_score"])
        entry["_rrf"] += 1.0 / (RRF_K + rank)
    for rank, row in enumerate(lexical_rows, start=1):
        entry = merged.setdefault(str(row["chunk_id"]), {**row, "vector_score": 0.0, "lexical_score": 0.0, "_rrf": 0.0})
        entry["page"] = entry.get("page") if entry.get("page") is not None else row.get("page")
        entry["section"] = entry.get("section") or row.get("section")
        entry["lexical_score"] = float(row["lexical_score"])
        entry["_rrf"] += 1.0 / (RRF_K + rank)
    ranked = sorted(merged.values(), key=lambda e: e["_rrf"], reverse=True)[:top_k]
    hits = []
    for entry in ranked:
        hits.append({
            "chunk_id": str(entry["chunk_id"]),
            "document_id": str(entry["document_id"]),
            "file_name": entry["file_name"],
            "chunk_index": entry["chunk_index"],
            "page": entry.get("page"),
            "section": entry.get("section"),
            "score": round(entry["_rrf"], 6),
            "vector_score": round(entry["vector_score"], 6),
            "lexical_score": round(entry["lexical_score"], 6),
            "content": entry["content"],
            "classification": entry["classification"],
            "citation": _citation(entry["file_name"], entry.get("page"), entry.get("section")),
        })
    return hits


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)

"""Knowledge collections, the ingestion pipeline (upload), tombstoning, hybrid search and batch embeddings."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from fastapi.responses import JSONResponse

from agentic.platform.api.deps import enforce_rate_limit, get_container, require
from agentic.core.pagination import decode_cursor, encode_cursor
from agentic.platform.api.schemas import (
    CollectionCreate,
    CollectionOut,
    CollectionPage,
    DocumentOut,
    DocumentPage,
    EmbedRequest,
    EmbedResponse,
    ErrorEnvelope,
    SearchRequest,
    SearchResponse,
)
from agentic.core.errors import AppError
from agentic.core.observability.context import current_trace_id
from agentic.identity.auth import Principal

router = APIRouter(prefix="/v1/knowledge", tags=["Knowledge base"])


@router.get("/collections", response_model=CollectionPage, summary="List knowledge collections")
def list_collections(limit: int = Query(50, ge=1, le=100), principal: Principal = Depends(require("knowledge:read"))) -> dict:
    rows = get_container().knowledge.list_collections(principal.tenant_id)
    return {"items": rows[:limit], "next_cursor": None}


@router.post("/collections", response_model=CollectionOut, status_code=201, summary="Create a collection",
             description="Each collection records its embedding model and dimensions; mixed dimensions are refused.",
             responses={409: {"model": ErrorEnvelope}})
def create_collection(body: CollectionCreate, principal: Principal = Depends(require("knowledge:write"))) -> dict:
    return get_container().knowledge.create_collection(principal.tenant_id, body.name)


@router.get("/collections/{collection_id}/documents", response_model=DocumentPage,
            summary="List documents in a collection", description="Newest first. Tombstoned documents are included with status deleted.")
def list_documents(collection_id: UUID, limit: int = Query(50, ge=1, le=100), cursor: str | None = None,
                   principal: Principal = Depends(require("knowledge:read"))) -> dict:
    rows = get_container().knowledge.list_documents(principal.tenant_id, str(collection_id))
    start = 0
    if cursor:
        created_at, row_id = decode_cursor(cursor)
        start = next((i + 1 for i, r in enumerate(rows) if str(r["id"]) == row_id), len(rows))
    page = rows[start:start + limit]
    nxt = encode_cursor(page[-1]["created_at"], page[-1]["id"]) if start + limit < len(rows) and page else None
    return {"items": page, "next_cursor": nxt}


@router.post(
    "/collections/{collection_id}/documents",
    response_model=DocumentOut,
    status_code=201,
    summary="Upload a document into the ingestion pipeline",
    description=(
        "Runs scan, parse, normalize, classify, chunk, embed, index and publish synchronously and returns the document "
        "with its step log. Supported: PDF, DOCX, HTML, Markdown, plain text. Re-uploading identical bytes returns the "
        "existing document with 200 (idempotent)."
    ),
    responses={
        200: {"description": "Identical content already ingested (idempotent replay)", "model": DocumentOut},
        413: {"model": ErrorEnvelope}, 415: {"model": ErrorEnvelope},
        422: {"model": ErrorEnvelope, "description": "Scan blocked, empty or unprocessable file"},
    },
    dependencies=[Depends(enforce_rate_limit)],
)
def upload_document(collection_id: UUID, response: Response, file: UploadFile = File(..., description="The document"),
                    principal: Principal = Depends(require("knowledge:write"))) -> dict:
    c = get_container()
    data = file.file.read(c.settings.max_upload_bytes + 1)
    if len(data) > c.settings.max_upload_bytes:
        raise AppError(413, "PAYLOAD_TOO_LARGE", "File exceeds the upload limit",
                       {"max_bytes": c.settings.max_upload_bytes})
    name = (file.filename or "upload.txt")[:200]
    doc, created = c.knowledge.ingest(tenant_id=principal.tenant_id, actor_id=principal.user_id,
                                      collection_id=str(collection_id), file_name=name, data=data)
    c.audit.record(tenant_id=principal.tenant_id, actor_id=principal.user_id, action="knowledge.document.ingested",
                   resource_type="document", resource_id=str(doc["id"]), trace_id=current_trace_id(),
                   event={"created": created, "status": doc["status"], "classification": doc["classification"],
                          "chunks": doc["chunk_count"]})
    if not created:
        return JSONResponse(status_code=200, content=_jsonable(doc))
    response.status_code = 201
    return doc


def _jsonable(row: dict) -> dict:
    from fastapi.encoders import jsonable_encoder

    return jsonable_encoder(row)


@router.delete("/documents/{document_id}", response_model=DocumentOut, summary="Tombstone a document",
               description="Removes all chunks from retrieval immediately and marks the document deleted. Source bytes are not retained.")
def delete_document(document_id: UUID, principal: Principal = Depends(require("knowledge:write"))) -> dict:
    c = get_container()
    doc = c.knowledge.delete_document(principal.tenant_id, principal.user_id, str(document_id))
    c.audit.record(tenant_id=principal.tenant_id, actor_id=principal.user_id, action="knowledge.document.deleted",
                   resource_type="document", resource_id=str(document_id), trace_id=current_trace_id(), event={})
    return doc


@router.post("/search", response_model=SearchResponse, summary="Hybrid search with citations",
             description=(
                 "Vector cosine (pgvector HNSW) and PostgreSQL full-text search, fused with reciprocal rank fusion. "
                 "Results are filtered by tenant and by the caller's clearance before content is returned."
             ))
def search(body: SearchRequest, principal: Principal = Depends(require("knowledge:read"))) -> dict:
    c = get_container()
    filters = body.filters
    return c.knowledge.search(
        tenant_id=principal.tenant_id, roles=list(principal.roles), collection_id=str(body.collection_id),
        query=body.query, top_k=body.top_k,
        classification=filters.classification if filters else None,
        file_name=filters.file_name if filters else None,
    )


@router.post("/embeddings", response_model=EmbedResponse, summary="Batch embedding API (PRD-007)",
             description="Returns vectors from the configured provider (Azure OpenAI or the local hash embedder). Max 64 texts.",
             dependencies=[Depends(enforce_rate_limit)])
def embed(body: EmbedRequest, principal: Principal = Depends(require("knowledge:read"))) -> dict:
    return get_container().knowledge.embed_texts(body.texts)

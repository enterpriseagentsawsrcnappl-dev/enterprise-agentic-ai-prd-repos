# Request flow of one document upload

This sequence shows one upload passing through the ingestion steps of `KnowledgeService.ingest`, from the caller to the published document. The chapter has no HTTP API of its own, so the caller is a library call, normally the upload route in the platform API. Each step is recorded in the document's `steps` list.

```mermaid
sequenceDiagram
  participant Caller as "Caller platform route"
  participant Svc as "KnowledgeService"
  participant DB as "PostgreSQL"
  participant Emb as "Embeddings"
  Caller->>Svc: ingest tenant collection file bytes
  Svc->>DB: get_collection and check dimensions
  Svc->>Svc: sha256 checksum and size limit
  Svc->>DB: find ready document with same checksum
  alt duplicate upload
    DB-->>Svc: existing document
    Svc-->>Caller: document created=False
  else new upload
    Svc->>DB: insert document status processing
    Svc->>Svc: scan then parse into segments
    Svc->>Svc: normalize classify chunk
    Svc->>Emb: embed_documents chunk texts
    Emb-->>Svc: vectors
    Svc->>DB: delete and insert chunks in one transaction
    Svc->>DB: update status ready with classification and steps
    Svc-->>Caller: document created=True
  end
```

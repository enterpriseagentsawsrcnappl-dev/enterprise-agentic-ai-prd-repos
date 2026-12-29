# ch24-knowledge-rag

**Book chapter 24: Enterprise RAG Pipelines and Data Governance.** Knowledge platform: ingestion (scan, parse, normalise, classify, chunk) and hybrid retrieval with reciprocal rank fusion over pgvector and full-text search.

## Architecture and flow diagrams

### Architecture

```mermaid
flowchart LR
  Caller["Caller such as ch26 knowledge routes"] --> Svc["KnowledgeService in knowledge service.py"]
  Svc --> Scan["scan and parse in parsers.py"]
  Scan --> Pre["normalize classify chunk in preprocess.py"]
  Svc --> Emb["build_embedder in embeddings.py"]
  Emb --> Azure["AzureOpenAIEmbedder Azure OpenAI"]
  Emb --> Local["LocalHashEmbedder local stand-in"]
  Svc --> Rbac["allowed_classifications in identity rbac.py"]
  Svc --> Core["agentic-core Database Settings logging"]
  Core --> PG[("PostgreSQL with pgvector and full text")]
  Svc --> PG
  Svc --> Tables["knowledge_collections knowledge_documents knowledge_chunks"]
  Tables --> PG
```

Source: [`docs/architecture.md`](docs/architecture.md)

### Request flow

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

Source: [`docs/request-flow.md`](docs/request-flow.md)

### Agentic flow

```mermaid
stateDiagram-v2
  [*] --> Received
  Received --> Duplicate : same checksum already live
  Received --> Processing : insert document status processing
  Processing --> Scanning : scan
  Scanning --> Parsing : parse
  Parsing --> Failed : no extractable text
  Parsing --> Normalizing : normalize
  Normalizing --> Classifying : classify
  Classifying --> Chunking : chunk
  Chunking --> Embedding : embed
  Embedding --> Indexing : index in transaction
  Indexing --> Ready : publish and status ready
  Scanning --> Failed : error
  Parsing --> Failed : error
  Embedding --> Failed : error
  Indexing --> Failed : error
  Ready --> Deleted : delete_document tombstone
  Duplicate --> [*]
  Failed --> [*]
  Deleted --> [*]
  Ready --> [*]
```

Source: [`docs/agentic-flow.md`](docs/agentic-flow.md)

### MCP and agent invocations

```mermaid
sequenceDiagram
  participant Tool as "Caller knowledge.search tool in ch26"
  participant Svc as "KnowledgeService search"
  participant Rbac as "allowed_classifications"
  participant DB as "PostgreSQL"
  Tool->>Svc: search tenant roles collection query top_k
  Svc->>DB: get_collection for tenant
  Svc->>Rbac: roles to allowed classifications
  Rbac-->>Svc: list such as public internal
  Svc->>DB: vector query cosine distance filtered by tenant and classification
  Svc->>DB: full text query websearch_to_tsquery filtered the same way
  DB-->>Svc: vector rows and lexical rows
  Svc->>Svc: fuse_rrf with k 60
  Svc-->>Tool: query retrieval hybrid-rrf hits
```

Source: [`docs/mcp-agent-invocations.md`](docs/mcp-agent-invocations.md)

## Contents

| File | Purpose |
|---|---|
| `agentic/knowledge/ingestion/parsers.py` | Content-type detection and parsing (scan -> parse). |
| `agentic/knowledge/ingestion/preprocess.py` | Normalization, sensitivity classification and chunking (normalize, classify, chunk). |
| `agentic/knowledge/service.py` | Knowledge service: collections, the ingestion pipeline, tombstoning and hybrid retrieval. |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Bundled from other chapters

These modules are copies of the owning repo's files, so this repo runs without it. Coverage omits them: they are tested in the owning repo. Update a copy when the owner changes.

| File | Owned by |
|---|---|
| `agentic/embeddings/embeddings.py` | `ch38-embeddings-vector` |
| `agentic/identity/rbac.py` | `ch32-identity` |

## Third-party dependencies (pinned)

- `beautifulsoup4==4.15.0`
- `langchain-core==1.9.7`
- `langchain-openai==1.8.11`
- `psycopg[binary]==3.3.11`
- `pyjwt==2.15.1`
- `pypdf==7.4.2`
- `python-docx==1.2.0`
- `redis==8.2.1`

## Install

This repo installs on its own, with `agentic-core` alongside it. Run from the monorepo root folder:

```bash
pip install -e agentic-core
pip install -e ch24-knowledge-rag
```

## Tests

100 unit tests in `tests/unit/`.

```bash
cd ch24-knowledge-rag
pytest tests/unit
pytest tests/unit --cov=agentic --cov-report=term-missing   # line coverage
```

## Namespace

Python namespace `agentic.*` (PEP 420). This repo ships the modules under its own `agentic/` subpackage, plus the bundled copies listed above.

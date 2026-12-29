# ch21-connectors

**Book chapter 21: Enterprise API and System Integration Patterns.** HTTP JSON connector with an egress allowlist, test-before-enable and sync into the ingestion pipeline.

## Architecture and flow diagrams

### Architecture

```mermaid
flowchart LR
  Host["Host API caller (outside this chapter)"] --> CS["ConnectorService in http_json.py"]
  CS --> Egress["check_destination egress policy"]
  Egress --> Remote["Remote JSON endpoint on allowlisted host"]
  CS --> KS["KnowledgeService in knowledge service.py"]
  KS --> Pipe["scan parse normalize classify chunk pipeline"]
  KS --> Emb["Embeddings injected into KnowledgeService"]
  Emb --> Local["LocalHashEmbedder local stand-in"]
  Emb --> Cloud["AzureOpenAIEmbedder cloud option"]
  CS --> Conn[("connectors table with config and last_sync")]
  KS --> Docs[("knowledge_documents and knowledge_chunks tables")]
  Settings["Settings allow_private_egress"] --> Egress
```

Source: [`docs/architecture.md`](docs/architecture.md)

### Request flow

```mermaid
sequenceDiagram
  participant Host as "Host API (outside this chapter)"
  participant CS as "ConnectorService"
  participant DB as "Postgres connectors table"
  participant Remote as "Remote JSON endpoint"
  participant KS as "KnowledgeService"
  Host->>CS: sync(tenant_id, actor_id, connector_id)
  CS->>DB: load connector row
  CS->>CS: require status enabled and read cursor
  CS->>CS: check_destination on base_url and path
  CS->>Remote: GET with no redirects, 5 second timeout
  Remote-->>CS: JSON list or items object
  loop each item updated after cursor with a body
    CS->>KS: ingest(collection_id, file_name, data, source_uri)
    KS->>KS: scan, parse, normalize, classify, chunk, embed, index
    KS-->>CS: document and created flag
  end
  CS->>DB: UPDATE last_sync with items_ingested and cursor
  CS-->>Host: connector, items_ingested, cursor
```

Source: [`docs/request-flow.md`](docs/request-flow.md)

### Agentic flow

```mermaid
stateDiagram-v2
  [*] --> configured : create after egress check
  configured --> configured : test ok
  configured --> error : test fails
  configured --> enabled : set_enabled true after ok test
  enabled --> enabled : test ok or sync
  enabled --> error : test fails
  enabled --> disabled : set_enabled false
  disabled --> enabled : set_enabled true after ok test
  error --> configured : test ok
```

Source: [`docs/agentic-flow.md`](docs/agentic-flow.md)

### MCP and agent invocations

```mermaid
sequenceDiagram
  participant Host as "Host caller (outside this chapter)"
  participant CS as "ConnectorService"
  participant Egress as "check_destination"
  participant KS as "KnowledgeService.ingest"
  Host->>CS: sync(tenant_id, actor_id, connector_id)
  CS->>Egress: check_destination(url, allowlist, settings)
  Egress-->>CS: pass or raise EGRESS_DENIED
  CS->>KS: ingest for each new item
  KS-->>CS: document and created flag
  CS-->>Host: items_ingested and cursor
```

Source: [`docs/mcp-agent-invocations.md`](docs/mcp-agent-invocations.md)

## Contents

| File | Purpose |
|---|---|
| `agentic/connectors/http_json.py` | Connector framework  with one implemented kind: http_json. |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Bundled from other chapters

These modules are copies of the owning repo's files, so this repo runs without it. Coverage omits them: they are tested in the owning repo. Update a copy when the owner changes.

| File | Owned by |
|---|---|
| `agentic/embeddings/embeddings.py` | `ch38-embeddings-vector` |
| `agentic/identity/rbac.py` | `ch32-identity` |
| `agentic/knowledge/ingestion/parsers.py` | `ch24-knowledge-rag` |
| `agentic/knowledge/ingestion/preprocess.py` | `ch24-knowledge-rag` |
| `agentic/knowledge/service.py` | `ch24-knowledge-rag` |

## Third-party dependencies (pinned)

- `beautifulsoup4==4.15.0`
- `httpx==0.29.0`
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
pip install -e ch21-connectors
```

## Tests

52 unit tests in `tests/unit/`.

```bash
cd ch21-connectors
pytest tests/unit
pytest tests/unit --cov=agentic --cov-report=term-missing   # line coverage
```

## Namespace

Python namespace `agentic.*` (PEP 420). This repo ships the modules under its own `agentic/` subpackage, plus the bundled copies listed above.

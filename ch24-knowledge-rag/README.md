# ch24-knowledge-rag

**Book chapter 24: Enterprise RAG Pipelines and Data Governance.** Knowledge platform: ingestion (scan, parse, normalise, classify, chunk) and hybrid retrieval with reciprocal rank fusion over pgvector and full-text search.

## Contents

| File | Purpose |
|---|---|
| `agentic/knowledge/ingestion/parsers.py` | Content-type detection and parsing. |
| `agentic/knowledge/ingestion/preprocess.py` | Normalization, sensitivity classification and chunking. |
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

This repo installs on its own, with `agentic-core` alongside it. Run from the `prd-repos` folder:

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

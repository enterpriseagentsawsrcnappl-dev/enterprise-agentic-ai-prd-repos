# ch38-embeddings-vector

**Book chapter 38: Semantic Memory, Vector Databases and Knowledge Retrieval.** Embedding providers (local hash for offline work, Azure OpenAI when configured) and vector helpers for pgvector.

## Contents

| File | Purpose |
|---|---|
| `agentic/embeddings/embeddings.py` | Embedding providers, exposed through LangChain's Embeddings interface. |

## Shared package

`agentic-core` is the only shared package. This repo has no other chapter dependency.

## Third-party dependencies (pinned)

- `langchain-core==1.9.7`
- `langchain-openai==1.8.11`

## Install

This repo installs on its own, with `agentic-core` alongside it. Run from the `prd-repos` folder:

```bash
pip install -e agentic-core
pip install -e ch38-embeddings-vector
```

## Tests

19 unit tests in `tests/unit/`.

```bash
cd ch38-embeddings-vector
pytest tests/unit
pytest tests/unit --cov=agentic --cov-report=term-missing   # line coverage
```

## Namespace

Python namespace `agentic.*` (PEP 420). This repo ships the modules under its own `agentic/` subpackage, plus the bundled copies listed above.

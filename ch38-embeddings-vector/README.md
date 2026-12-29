# ch38-embeddings-vector

**Book chapter 38: Semantic Memory, Vector Databases and Knowledge Retrieval.** Embedding providers (local hash for offline work, Azure OpenAI when configured) and vector helpers for pgvector.

## Architecture and flow diagrams

### Architecture

```mermaid
flowchart LR
  Caller["Caller (ingestion or retrieval code)"] --> Factory["build_embedder in agentic/embeddings/embeddings.py"]
  Settings["Settings from agentic.core.config"] --> Factory
  Factory -->|"provider azure_openai"| Azure["AzureOpenAIEmbedder"]
  Factory -->|"any other provider"| Local["LocalHashEmbedder local stand-in"]
  Azure --> LCAzure["AzureOpenAIEmbeddings from langchain-openai"]
  LCAzure --> AOAI[("Azure OpenAI text-embedding deployment")]
  Local --> Hash["blake2b feature hashing in process"]
  Caller --> Literal["vector_literal for pgvector text input"]
  Caller --> Name["embedder_model_name returns model_name label"]
```

Source: [`docs/architecture.md`](docs/architecture.md)

### Request flow

```mermaid
sequenceDiagram
  participant C as "Caller"
  participant F as "build_embedder"
  participant E as "Embedder"
  participant P as "Provider"
  participant V as "vector_literal"
  C->>F: build_embedder(settings)
  alt provider is azure_openai
    F->>E: AzureOpenAIEmbedder(settings)
    E->>E: check endpoint and api key present
    E-->>F: client built or RuntimeError
  else any other provider
    F->>E: LocalHashEmbedder(embedding_dimensions)
  end
  F-->>C: embedder
  C->>E: embed_documents(texts) or embed_query(text)
  E->>P: Azure embeddings call or local hashing
  P-->>E: list of float vectors
  E-->>C: vectors
  C->>V: vector_literal(vector)
  V-->>C: pgvector text literal
```

Source: [`docs/request-flow.md`](docs/request-flow.md)

### Agentic flow

```mermaid
stateDiagram-v2
  state "Tokenise and drop stop words" as Tokenise
  state "Add bigram features" as Bigrams
  state "Hash feature to index and sign" as Hash
  state "Accumulate weighted counts" as Accumulate
  state "L2 normalise" as Normalise
  [*] --> Tokenise : embed_query or embed_documents
  Tokenise --> Bigrams : tokens found
  Tokenise --> Normalise : no tokens
  Bigrams --> Hash : unigram and bigram counter
  Hash --> Accumulate : index from blake2b digest
  Accumulate --> Normalise : next feature
  Normalise --> [*] : vector of dimensions length
```

Source: [`docs/agentic-flow.md`](docs/agentic-flow.md)

### MCP and agent invocations

```mermaid
sequenceDiagram
  participant Caller as "Caller without MCP"
  participant F as "build_embedder"
  participant E as "Embedder"
  Caller->>F: build_embedder(settings)
  F-->>Caller: embedder instance
  Caller->>E: embed_query(text)
  alt Azure provider without endpoint or key
    E-->>Caller: RuntimeError on construction
  else configured or local
    E-->>Caller: normalised or Azure vector
  end
```

Source: [`docs/mcp-agent-invocations.md`](docs/mcp-agent-invocations.md)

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

This repo installs on its own, with `agentic-core` alongside it. Run from the monorepo root folder:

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

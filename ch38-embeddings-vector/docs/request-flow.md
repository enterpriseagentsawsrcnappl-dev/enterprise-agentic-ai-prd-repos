# Embedding request flow
This repo has no API routes, so the diagram follows one embedding call from a caller through the factory to the provider and back to the pgvector literal. The Azure path needs an endpoint and key or it fails at construction. The local path needs no credentials and returns a normalised vector.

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

# Knowledge RAG architecture

This diagram shows the components of the knowledge platform in this chapter: the ingestion pipeline modules, the knowledge service that owns collections and retrieval, and the storage and embedding dependencies. The `agentic-core` package supplies settings, the database wrapper and logging. Two modules are bundled copies of files owned by other chapters.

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

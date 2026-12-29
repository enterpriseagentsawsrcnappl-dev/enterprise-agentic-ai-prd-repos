# Embedding providers architecture
The module exposes one factory, build_embedder, that returns either an Azure OpenAI embedder or a local hash embedder, both behind the LangChain Embeddings interface. The local hash embedder is a local stand-in for the Azure OpenAI model and is not a neural model. The vector_literal helper formats vectors for pgvector storage.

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

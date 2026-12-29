# Architecture of the connector framework and ingestion sync

This diagram shows ConnectorService in `agentic/connectors/http_json.py` checking each outbound URL against an egress policy, fetching JSON items from the remote endpoint, and handing each item to KnowledgeService.ingest. The ingestion pipeline and embedder are shared with uploads, so connector documents get the same classification and chunking. The embedder is injected, and the hash embedder is a local stand-in for the cloud embedding option.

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

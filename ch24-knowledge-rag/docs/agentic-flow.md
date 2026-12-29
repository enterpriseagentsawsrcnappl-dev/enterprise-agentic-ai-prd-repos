# Main control flow of the knowledge ingestion pipeline (library, not an agent)

This state diagram shows the document lifecycle driven by `KnowledgeService.ingest`, `_mark_failed` and `delete_document`. The pipeline runs the steps scan through publish in order, and any error moves the document to failed. An identical checksum returns the existing live document instead of starting again.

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

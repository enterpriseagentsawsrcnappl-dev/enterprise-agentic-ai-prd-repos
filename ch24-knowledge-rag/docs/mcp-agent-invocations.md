# Knowledge search call path (no MCP or agent invocation in this chapter)

This chapter defines no MCP tool and no agent, so there is no MCP invocation to show. The closest call path is `KnowledgeService.search`, which the platform's `knowledge.search` MCP tool calls. It enforces tenant scope and clearance through `allowed_classifications` and then fuses vector and full-text results with reciprocal rank fusion.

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

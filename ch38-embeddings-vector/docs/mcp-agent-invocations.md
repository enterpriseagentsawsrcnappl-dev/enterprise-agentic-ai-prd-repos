# Embedding calls without MCP or a tool registry
This chapter has no MCP client, tool registry or agent loop, so the diagram shows the closest call path: a caller asks the factory for an embedder and calls it directly. No policy or approval check runs in this module; the only guard is the provider configuration check in AzureOpenAIEmbedder.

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

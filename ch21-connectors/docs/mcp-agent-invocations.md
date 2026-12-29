# MCP agent invocations from the connector layer (none in this chapter, closest path shown)

This chapter has no MCP client, tool registry or agent tool call, so no MCP invocation is shown. The closest path is the connector sync, which checks the egress policy before any outbound request and then feeds each fetched item into KnowledgeService.ingest, the same pipeline that uploads use. No policy decision point is consulted on this path.

```mermaid
sequenceDiagram
  participant Host as "Host caller (outside this chapter)"
  participant CS as "ConnectorService"
  participant Egress as "check_destination"
  participant KS as "KnowledgeService.ingest"
  Host->>CS: sync(tenant_id, actor_id, connector_id)
  CS->>Egress: check_destination(url, allowlist, settings)
  Egress-->>CS: pass or raise EGRESS_DENIED
  CS->>KS: ingest for each new item
  KS-->>CS: document and created flag
  CS-->>Host: items_ingested and cursor
```

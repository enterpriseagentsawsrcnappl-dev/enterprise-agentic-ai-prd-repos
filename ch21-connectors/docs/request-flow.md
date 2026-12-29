# Request flow of one connector sync

This chapter has no HTTP routes, so the sequence starts at a host call to ConnectorService.sync for an enabled connector. The service reads the stored cursor, checks the destination, and fetches up to 200 items from the endpoint. Each item newer than the cursor is ingested through KnowledgeService, and the new cursor and item count are saved to the connector row before the response is returned.

```mermaid
sequenceDiagram
  participant Host as "Host API (outside this chapter)"
  participant CS as "ConnectorService"
  participant DB as "Postgres connectors table"
  participant Remote as "Remote JSON endpoint"
  participant KS as "KnowledgeService"
  Host->>CS: sync(tenant_id, actor_id, connector_id)
  CS->>DB: load connector row
  CS->>CS: require status enabled and read cursor
  CS->>CS: check_destination on base_url and path
  CS->>Remote: GET with no redirects, 5 second timeout
  Remote-->>CS: JSON list or items object
  loop each item updated after cursor with a body
    CS->>KS: ingest(collection_id, file_name, data, source_uri)
    KS->>KS: scan, parse, normalize, classify, chunk, embed, index
    KS-->>CS: document and created flag
  end
  CS->>DB: UPDATE last_sync with items_ingested and cursor
  CS-->>Host: connector, items_ingested, cursor
```

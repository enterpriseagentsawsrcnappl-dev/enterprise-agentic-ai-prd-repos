# Request flow of one API call in the Azure topology

This sequence follows one authenticated API call through the deployed Container App, from ingress to the response. The chapter has no application code, so the API, OPA sidecar and data services are the components that the Bicep template wires together. Secrets were already loaded into the revision at start-up from Key Vault, so no request reads Key Vault.

```mermaid
sequenceDiagram
  participant C as "Client"
  participant I as "Container Apps ingress"
  participant API as "API container port 8000"
  participant OPA as "OPA sidecar localhost 8181"
  participant PG as "PostgreSQL Flexible Server"
  participant R as "Azure Cache for Redis"
  participant AI as "Azure OpenAI"
  C->>I: HTTPS request to api FQDN
  I->>API: forward to targetPort 8000
  API->>R: rate limit counter
  API->>PG: read or write rows
  API->>OPA: policy decision for tool call
  OPA-->>API: allow or deny
  API->>AI: chat or embedding call for classified content
  AI-->>API: completion or vectors
  API-->>I: JSON response with X-Trace-Id
  I-->>C: response
```

# Deployment and secret path (no MCP or agent invocation in this chapter)

This chapter defines no MCP tool and no agent, so it has no MCP invocation. The closest call path is the deployment path, where the Container App pulls its image from ACR and resolves its Key Vault secret references through the user-assigned managed identity before the API starts. The sequence shows that start-up path.

```mermaid
sequenceDiagram
  participant Op as "Operator"
  participant ARM as "Azure Resource Manager"
  participant App as "Container App api revision"
  participant MI as "User-assigned managed identity"
  participant ACR as "Container Registry"
  participant KV as "Key Vault"
  Op->>ARM: az deployment group create with secure parameters
  ARM->>App: create revision with identity and secret references
  App->>MI: request token for registry pull
  MI->>ACR: pull agentic-api and agentic-opa images with AcrPull
  App->>MI: request token for secrets
  MI->>KV: read jwt-secret database-url redis-url azure-openai-api-key
  KV-->>App: secret values as container environment
  App->>App: start API on port 8000 and OPA on 8181
```

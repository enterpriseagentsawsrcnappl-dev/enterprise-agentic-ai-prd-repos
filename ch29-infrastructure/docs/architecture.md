# Azure deployment architecture

This diagram shows the Azure resources that `azure/main.bicep` creates and how the API container reaches its dependencies. Secrets are read from Key Vault through a user-assigned managed identity, and the API reaches the OPA policy engine on localhost. The AWS Terraform scaffold is a separate path: it currently defines only a VPC network module and is not used by the Azure deployment.

```mermaid
flowchart LR
  Op["Operator with az CLI and Bicep"] --> ARM["Azure Resource Manager deployment main.bicep"]
  ARM --> LA["Log Analytics workspace"]
  ARM --> ACR["Azure Container Registry agentic-api and agentic-opa"]
  ARM --> MI["User-assigned managed identity"]
  ARM --> KV["Key Vault RBAC mode with four secrets"]
  ARM --> PG[("PostgreSQL Flexible Server 16 with VECTOR")]
  ARM --> Redis[("Azure Cache for Redis Basic C0 TLS")]
  ARM --> AOAI["Azure OpenAI gpt-4o-mini and text-embedding-3-small"]
  ARM --> Env["Container Apps environment"]
  Env --> Job["Container Apps job migrate"]
  Env --> App["Container App api with OPA sidecar"]
  MI --> KV
  MI --> ACR
  App --> PG
  App --> Redis
  App --> AOAI
  App --> OPA["OPA sidecar on localhost 8181"]
  Job --> PG
  Env --> LA
  TF["terraform AWS scaffold network module VPC and private subnet"] -.-> NotUsed["Not used by Azure path"]
```

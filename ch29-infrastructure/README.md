# ch29-infrastructure

**Book chapter 29: Agent Deployment, CI/CD and Infrastructure as Code.** Azure deployment (Bicep: Container Apps, PostgreSQL with pgvector, Azure OpenAI, Key Vault) and an AWS Terraform reference scaffold.

## Architecture and flow diagrams

### Architecture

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

Source: [`docs/architecture.md`](docs/architecture.md)

### Request flow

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

Source: [`docs/request-flow.md`](docs/request-flow.md)

### Agentic flow

```mermaid
stateDiagram-v2
  [*] --> ResourceGroup : az group create
  ResourceGroup --> Infrastructure : az deployment group create main.bicep
  Infrastructure --> Images : docker build and push agentic-api and agentic-opa
  Images --> Migrating : containerapp job start migrate
  Migrating --> Migrated : job execution Succeeded
  Migrating --> MigrationFailed : job execution failed
  MigrationFailed --> Migrating : forward fix migration then rerun
  Migrated --> Released : redeploy with apiImageTag and opaImageTag
  Released --> Verified : curl health ready all ok
  Released --> RolledBack : degraded or bad build
  RolledBack --> Released : traffic shift or image rollback
  Verified --> [*]
```

Source: [`docs/agentic-flow.md`](docs/agentic-flow.md)

### MCP and agent invocations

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

Source: [`docs/mcp-agent-invocations.md`](docs/mcp-agent-invocations.md)

## Contents

- `azure/main.bicep`: the Azure deployment. Container Apps (API with an OPA sidecar), a migration job, PostgreSQL Flexible Server 16 with pgvector allow-listed, Azure OpenAI (`gpt-4o-mini` and `text-embedding-3-small`), Azure Cache for Redis, Key Vault, Azure Container Registry and Log Analytics.
- `azure/main.parameters.example.json`: parameter example. Secrets are supplied at deploy time, never stored in the file.
- `azure/README.md`: deployment and rollback guide.
- `terraform/`: an AWS reference scaffold (VPC network module and a dev environment). It is not used by the Azure path.

## Files

- `terraform/environments/dev/main.tf`
- `terraform/environments/dev/outputs.tf`
- `terraform/environments/dev/providers.tf`
- `terraform/environments/dev/variables.tf`
- `terraform/environments/dev/versions.tf`
- `terraform/modules/network/main.tf`
- `terraform/modules/network/outputs.tf`
- `terraform/modules/network/variables.tf`
- `terraform/providers.tf`
- `terraform/variables.tf`
- `terraform/versions.tf`

## Validate

```bash
bicep build azure/main.bicep
bicep lint azure/main.bicep
cd terraform/environments/dev
terraform init -backend=false
terraform validate
```

## Deploy

Follow `azure/README.md`. The template has not been deployed to a live subscription from this repository.

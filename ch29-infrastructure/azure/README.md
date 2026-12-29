# Azure deployment (Container Apps, PostgreSQL + pgvector, Azure OpenAI)

This folder deploys the platform to Azure. Local development uses Docker Compose
(`infrastructure/docker/`); the same images run here.

**Status:** `main.bicep` compiles and lints cleanly (`bicep build`, `bicep lint`).
It has not been deployed to a live subscription from this repository. Treat the first
deployment to any environment as a supervised rollout and record the outputs.

## What gets created

| Resource | Purpose |
|---|---|
| Log Analytics workspace | Container logs for the Container Apps environment |
| Azure Container Registry (Basic) | `agentic-api` and `agentic-opa` images, pulled with a managed identity |
| User-assigned managed identity | Pulls images and reads Key Vault secrets (no stored credentials) |
| Key Vault (RBAC mode) | `jwt-secret`, `database-url`, `redis-url`, `azure-openai-api-key` |
| PostgreSQL Flexible Server 16 | Database `agentic`; `azure.extensions=VECTOR` allow-listed for pgvector |
| Azure Cache for Redis (Basic C0) | Rate limiting; TLS only (`rediss://`) |
| Azure OpenAI | `gpt-4o-mini` (chat) and `text-embedding-3-small` (1536-dim embeddings) |
| Container Apps environment | Hosts the API app and the migration job |
| Container Apps job `job-*-migrate-*` | Applies `database/migrations` once per file via `scripts/migrate.py` |
| Container App `ca-*-api-*` | API container (port 8000) plus OPA sidecar (port 8181, localhost only) |

The API runs with `LLM_PROVIDER=azure_openai` and `EMBEDDING_PROVIDER=azure_openai`.
`DEMO_SEED=false` and `ALLOW_PRIVATE_EGRESS=false`, so no demo users or private
network destinations exist in Azure.

Azure replaces the AWS defaults in the original pack for deployment and embeddings,
as requested. Bedrock and Aurora are not used.

## Prerequisites

- Azure CLI 2.6x or later, with the `containerapp` extension, and Bicep (`az bicep install`).
- Permission to create resources, plus Key Vault Secrets Officer on the target vault for the deployer. Key Vault RBAC is used, so Owner or Contributor alone does not grant secret write access.
- Azure OpenAI quota for `gpt-4o-mini` and `text-embedding-3-small` in `openAiLocation`.

## Deploy

```bash
RG=rg-agentic-dev
LOC=eastus2
az group create -n "$RG" -l "$LOC"

# Secrets come from the shell, never from a committed file.
export PG_PASS="$(openssl rand -base64 24 | tr -dc 'A-Za-z0-9' | head -c 32)"
export JWT="$(openssl rand -base64 48 | tr -dc 'A-Za-z0-9' | head -c 48)"
export GIT_SHA="$(git rev-parse --short HEAD)"   # or any immutable tag

# 1. Deploy infrastructure. Images are pushed in step 2, so pass a placeholder tag first if needed.
az deployment group create -g "$RG" -f infrastructure/azure/main.bicep \
  --parameters environmentName=dev apiImageTag="$GIT_SHA" opaImageTag="$GIT_SHA" \
  postgresAdminPassword="$PG_PASS" jwtSecret="$JWT"

ACR=$(az deployment group show -g "$RG" -n main --query properties.outputs.acrLoginServer.value -o tsv)
az acr login -n "${ACR%%.*}"

# 2. Build and push images (the same Dockerfiles as Compose; no secrets in the images).
docker build -f infrastructure/docker/Dockerfile.api -t "$ACR/agentic-api:$GIT_SHA" .
docker build -f infrastructure/docker/Dockerfile.opa -t "$ACR/agentic-opa:$GIT_SHA" .
docker push "$ACR/agentic-api:$GIT_SHA"
docker push "$ACR/agentic-opa:$GIT_SHA"

# 3. Run migrations, then roll out the API.
JOB=$(az deployment group show -g "$RG" -n main --query properties.outputs.migrationJobName.value -o tsv)
az containerapp job start -g "$RG" -n "$JOB"
az containerapp job execution list -g "$RG" -n "$JOB" -o table   # wait for Succeeded

API=$(az deployment group show -g "$RG" -n main --query properties.outputs.apiAppName.value -o tsv)
FQDN=$(az deployment group show -g "$RG" -n main --query properties.outputs.apiFqdn.value -o tsv)
curl -s "https://$FQDN/health/ready"     # expect postgres, redis and opa = ok, llm_provider and embedding_provider = azure_openai
```

Re-run the deployment with the new `apiImageTag` and `opaImageTag` (and a new
`revisionSuffix` if you want a named revision) to release.

## Rollback

Schema migrations are forward-only. Each migration file is applied once and recorded in
`schema_migrations`. Roll back application code, not the schema:

1. **Traffic shift (preferred, no redeploy):** the app uses `activeRevisionsMode: Multiple`.
   ```bash
   az containerapp revision list -g "$RG" -n "$API" -o table
   az containerapp ingress traffic set -g "$RG" -n "$API" \
     --revision-weight <previous-revision-name>=100
   ```
2. **Image rollback:** redeploy `main.bicep` with the previous `apiImageTag` and `opaImageTag`.
3. **Schema:** a migration that breaks the previous code needs a new forward migration
   (`database/migrations/00N_fix.sql`). Do not edit or delete applied files.
4. **Secret rotation:** redeploy with new secure parameters, or write a new secret version
   in Key Vault and restart the revision. Rotate `jwtSecret` only with a planned logout,
   because existing tokens become invalid.

Verify after a rollback: `/health/ready` is all `ok`, and `/v1/meta/build` shows the
expected version.

## Known gaps before production

- PostgreSQL and Key Vault allow public network access with an Azure-services firewall rule. Move to private endpoints and a delegated subnet.
- Redis is Basic (no replication). Use Standard or Premium with a private endpoint for production.
- Only the API's identity can read secrets. Create a separate identity per workload if more services are added.
- The database admin password is used for the application. Create a least-privilege application role for runtime use.
- The Azure OpenAI key is used for the application. Use managed identity with the `Cognitive Services OpenAI User` role and remove the key once the code path supports token auth.
- No WAF or custom domain is configured. Add Azure Front Door or Application Gateway with WAF in front of the API.
- Observability: the app exports OpenTelemetry when the `OTLP_ENDPOINT` setting (`otlp_endpoint`) is set. Point it at an Azure Monitor OTLP collector in production.

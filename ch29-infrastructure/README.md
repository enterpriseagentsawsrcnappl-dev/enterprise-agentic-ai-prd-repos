# ch29-infrastructure

**Book chapter 29: Agent Deployment, CI/CD and Infrastructure as Code.** Azure deployment (Bicep: Container Apps, PostgreSQL with pgvector, Azure OpenAI, Key Vault) and an AWS Terraform reference scaffold.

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

# Main control flow of the Azure deployment pipeline (infrastructure, not an agent)

This state diagram shows the manual deployment sequence in `azure/README.md`, from resource group creation to a verified rollout or a rollback. The chapter has no CI workflow file, so each step is an operator command. Migrations run as a Container Apps job before the API is released, and a failed health check leads to rollback of application code rather than the schema.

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

// Enterprise Agentic AI Platform: Azure deployment.
//
// Resources: Log Analytics, Azure Container Registry, user-assigned identity,
// Key Vault (RBAC), PostgreSQL Flexible Server 16 with the VECTOR (pgvector)
// extension allow-listed, Azure Cache for Redis, Azure OpenAI (chat +
// embedding deployments), a Container Apps environment, a migration Job and
// the API Container App (API + OPA sidecar).
//
// Secrets are never written to images or app settings in plain text: they are
// stored in Key Vault and referenced by the Container App via its identity.
//
// Validate:  bicep build infrastructure/azure/main.bicep
// Deploy:    see infrastructure/azure/README.md

targetScope = 'resourceGroup'

@description('Azure region for the platform resources.')
param location string = resourceGroup().location

@description('Short prefix for resource names (letters and digits only, max 8).')
@maxLength(8)
param namePrefix string = 'agentic'

@description('Environment name, for example dev, test or prod (max 4 characters).')
@maxLength(4)
param environmentName string = 'dev'

@description('Region for Azure OpenAI. Must offer the chosen models; may differ from location.')
param openAiLocation string = location

@description('Chat model version for the gpt-4o-mini deployment.')
param chatModelVersion string = '2024-07-18'

@description('Image tag of the API image pushed to the registry (for example a git SHA).')
param apiImageTag string = 'latest'

@description('Image tag of the OPA policy image pushed to the registry.')
param opaImageTag string = 'latest'

@description('Optional unique revision suffix. Set a new value per release to create a new revision.')
param revisionSuffix string = ''

@description('PostgreSQL administrator password. Use letters and digits only so the connection string needs no escaping.')
@secure()
param postgresAdminPassword string

@description('HS256 signing key for platform tokens (at least 32 random characters).')
@secure()
@minLength(32)
param jwtSecret string

@description('Tags applied to every resource.')
param tags object = {
  application: 'enterprise-agentic-ai-platform'
  environment: environmentName
}

var uniq = take(uniqueString(resourceGroup().id, namePrefix, environmentName), 6)
var baseName = toLower('${namePrefix}${environmentName}${uniq}')

// Built-in role definition IDs.
var roleKeyVaultSecretsUser = '4633458b-17de-408a-b874-0445c86b69e6'
var roleAcrPull = '7f951dda-4ed3-4680-a7ca-43fe172d538d'

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'log-${namePrefix}-${environmentName}'
  location: location
  tags: tags
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
  }
}

resource acr 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: take('acr${baseName}', 50)
  location: location
  tags: tags
  sku: { name: 'Basic' }
  properties: {
    adminUserEnabled: false
    publicNetworkAccess: 'Enabled'
  }
}

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'id-${namePrefix}-${environmentName}'
  location: location
  tags: tags
}

resource kv 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: take('kv${baseName}', 24)
  location: location
  tags: tags
  properties: {
    tenantId: subscription().tenantId
    sku: { family: 'A', name: 'standard' }
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 90
    publicNetworkAccess: 'Enabled' // Production: switch to private endpoints and deny by default.
  }
}

resource kvSecretsUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(kv.id, identity.id, roleKeyVaultSecretsUser)
  scope: kv
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleKeyVaultSecretsUser)
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource acrPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(acr.id, identity.id, roleAcrPull)
  scope: acr
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleAcrPull)
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// PostgreSQL Flexible Server with pgvector. The extension must be allow-listed
// before CREATE EXTENSION vector runs (scripts/migrate.py does that).
resource pg 'Microsoft.DBforPostgreSQL/flexibleServers@2023-12-01-preview' = {
  name: take('pg-${baseName}', 63)
  location: location
  tags: tags
  sku: {
    name: 'Standard_B2s'
    tier: 'Burstable'
  }
  properties: {
    version: '16'
    administratorLogin: 'pgadmin'
    administratorLoginPassword: postgresAdminPassword
    storage: { storageSizeGB: 32 }
    backup: {
      backupRetentionDays: 14
      geoRedundantBackup: 'Disabled'
    }
    highAvailability: { mode: 'Disabled' }
    network: { publicNetworkAccess: 'Enabled' } // Production: delegated subnet + private DNS zone.
  }
}

resource pgVector 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2023-12-01-preview' = {
  parent: pg
  name: 'azure.extensions'
  properties: {
    value: 'VECTOR'
    source: 'user-override'
  }
}

resource pgDb 'Microsoft.DBforPostgreSQL/flexibleServers/databases@2023-12-01-preview' = {
  parent: pg
  name: 'agentic'
  dependsOn: [ pgVector ]
  properties: {
    charset: 'UTF8'
    collation: 'en_US.utf8'
  }
}

// Allows Azure-hosted services (Container Apps) to reach the server. Tighten for production.
resource pgFirewallAzure 'Microsoft.DBforPostgreSQL/flexibleServers/firewallRules@2023-12-01-preview' = {
  parent: pg
  name: 'allow-azure-services'
  dependsOn: [ pgDb ]
  properties: {
    startIpAddress: '0.0.0.0'
    endIpAddress: '0.0.0.0'
  }
}

resource redis 'Microsoft.Cache/redis@2024-03-01' = {
  name: take('redis-${baseName}', 63)
  location: location
  tags: tags
  properties: {
    sku: { name: 'Basic', family: 'C', capacity: 0 }
    enableNonSslPort: false
    minimumTlsVersion: '1.2'
  }
}

resource openai 'Microsoft.CognitiveServices/accounts@2024-10-01' = {
  name: take('oai-${baseName}', 64)
  location: openAiLocation
  tags: tags
  kind: 'OpenAI'
  sku: { name: 'S0' }
  properties: {
    customSubDomainName: take('oai-${baseName}', 64)
    publicNetworkAccess: 'Enabled'
    disableLocalAuth: false
  }
}

resource embeddingDeployment 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: openai
  name: 'text-embedding-3-small'
  sku: { name: 'Standard', capacity: 120 }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'text-embedding-3-small'
      version: '1'
    }
  }
}

resource chatDeployment 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: openai
  name: 'gpt-4o-mini'
  dependsOn: [ embeddingDeployment ] // Serialise deployments in one account.
  sku: { name: 'Standard', capacity: 30 }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'gpt-4o-mini'
      version: chatModelVersion
    }
  }
}

// Secrets. Values are supplied at deploy time from secure parameters; rotate by redeploying
// with new values or by writing new secret versions directly in Key Vault.
resource secretJwt 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: kv
  name: 'jwt-secret'
  dependsOn: [ kvSecretsUser ]
  properties: { value: jwtSecret }
}

resource secretDatabaseUrl 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: kv
  name: 'database-url'
  dependsOn: [ kvSecretsUser, pgFirewallAzure ]
  properties: {
    value: 'postgresql://pgadmin:${postgresAdminPassword}@${pg.properties.fullyQualifiedDomainName}:5432/agentic?sslmode=require'
  }
}

resource secretRedisUrl 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: kv
  name: 'redis-url'
  dependsOn: [ kvSecretsUser ]
  properties: {
    value: 'rediss://:${redis.listKeys().primaryKey}@${redis.properties.hostName}:${redis.properties.sslPort}/0'
  }
}

resource secretOpenAiKey 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: kv
  name: 'azure-openai-api-key'
  dependsOn: [ kvSecretsUser ]
  properties: { value: openai.listKeys().key1 }
}

resource managedEnv 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: 'cae-${namePrefix}-${environmentName}'
  location: location
  tags: tags
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logs.properties.customerId
        sharedKey: logs.listKeys().primarySharedKey
      }
    }
  }
}

var registryConfig = [
  {
    server: acr.properties.loginServer
    identity: identity.id
  }
]

// Migration job: applies database/migrations once per file (scripts/migrate.py).
// Run it before each API rollout: az containerapp job start -n <migrationJobName> -g <rg>
resource migrationJob 'Microsoft.App/jobs@2024-03-01' = {
  name: 'job-${namePrefix}-migrate-${environmentName}'
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identity.id}': {}
    }
  }
  dependsOn: [ acrPull, secretDatabaseUrl ]
  properties: {
    environmentId: managedEnv.id
    configuration: {
      triggerType: 'Manual'
      replicaTimeout: 600
      replicaRetryLimit: 1
      registries: registryConfig
      secrets: [
        {
          name: 'database-url'
          keyVaultUrl: '${kv.properties.vaultUri}secrets/database-url'
          identity: identity.id
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'migrate'
          image: '${acr.properties.loginServer}/agentic-api:${apiImageTag}'
          command: [ 'python', 'scripts/migrate.py' ]
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
          env: [
            { name: 'DATABASE_URL', secretRef: 'database-url' }
          ]
        }
      ]
    }
  }
}

resource apiApp 'Microsoft.App/containerApps@2024-03-01' = {
  name: 'ca-${namePrefix}-api-${environmentName}'
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identity.id}': {}
    }
  }
  dependsOn: [
    acrPull
    kvSecretsUser
    secretJwt
    secretDatabaseUrl
    secretRedisUrl
    secretOpenAiKey
    chatDeployment
  ]
  properties: {
    managedEnvironmentId: managedEnv.id
    configuration: {
      // Multiple revisions let a release shift traffic back to the previous revision (rollback).
      activeRevisionsMode: 'Multiple'
      ingress: {
        external: true
        targetPort: 8000
        transport: 'http'
        allowInsecure: false
        traffic: [
          { latestRevision: true, weight: 100 }
        ]
      }
      registries: registryConfig
      secrets: [
        { name: 'jwt-secret', keyVaultUrl: '${kv.properties.vaultUri}secrets/jwt-secret', identity: identity.id }
        { name: 'database-url', keyVaultUrl: '${kv.properties.vaultUri}secrets/database-url', identity: identity.id }
        { name: 'redis-url', keyVaultUrl: '${kv.properties.vaultUri}secrets/redis-url', identity: identity.id }
        { name: 'azure-openai-api-key', keyVaultUrl: '${kv.properties.vaultUri}secrets/azure-openai-api-key', identity: identity.id }
      ]
    }
    template: {
      revisionSuffix: revisionSuffix
      containers: [
        {
          name: 'api'
          image: '${acr.properties.loginServer}/agentic-api:${apiImageTag}'
          resources: { cpu: json('0.5'), memory: '1Gi' }
          env: [
            { name: 'ENVIRONMENT', value: environmentName }
            { name: 'DATABASE_URL', secretRef: 'database-url' }
            { name: 'REDIS_URL', secretRef: 'redis-url' }
            { name: 'JWT_SECRET', secretRef: 'jwt-secret' }
            { name: 'OPA_URL', value: 'http://localhost:8181' }
            { name: 'LLM_PROVIDER', value: 'azure_openai' }
            { name: 'EMBEDDING_PROVIDER', value: 'azure_openai' }
            { name: 'AZURE_OPENAI_ENDPOINT', value: openai.properties.endpoint }
            { name: 'AZURE_OPENAI_API_KEY', secretRef: 'azure-openai-api-key' }
            { name: 'AZURE_OPENAI_CHAT_DEPLOYMENT', value: 'gpt-4o-mini' }
            { name: 'AZURE_OPENAI_EMBEDDING_DEPLOYMENT', value: 'text-embedding-3-small' }
            { name: 'DEMO_SEED', value: 'false' }
            { name: 'ALLOW_PRIVATE_EGRESS', value: 'false' }
          ]
          probes: [
            { type: 'Liveness', httpGet: { path: '/health/live', port: 8000 }, periodSeconds: 15 }
            { type: 'Readiness', httpGet: { path: '/health/ready', port: 8000 }, periodSeconds: 10 }
          ]
        }
        {
          // OPA sidecar: shares the pod network namespace, so the API reaches it on localhost.
          name: 'opa'
          image: '${acr.properties.loginServer}/agentic-opa:${opaImageTag}'
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
        }
      ]
      scale: {
        minReplicas: 1
        maxReplicas: 5
        rules: [
          {
            name: 'http-concurrency'
            http: { metadata: { concurrentRequests: '50' } }
          }
        ]
      }
    }
  }
}

output apiFqdn string = apiApp.properties.configuration.ingress.fqdn
output acrLoginServer string = acr.properties.loginServer
output keyVaultName string = kv.name
output migrationJobName string = migrationJob.name
output apiAppName string = apiApp.name
output openAiEndpoint string = openai.properties.endpoint
output postgresServer string = pg.properties.fullyQualifiedDomainName

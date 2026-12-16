// ---------------------------------------------------------------------------
// Resource-group-scope resources for the site crawler:
//   - User-assigned managed identity (runs the job, pulls the image, writes blobs)
//   - Storage account (no shared keys) + blob soft delete + 3 containers
//   - Azure Container Registry (admin user disabled; AcrPull via identity)
//   - Log Analytics workspace + Container Apps environment (Consumption)
//   - Container Apps Job with a manual trigger
//   - RBAC: Storage Blob Data Contributor + AcrPull for the identity
// ---------------------------------------------------------------------------
param prefix string
param environmentName string
param location string
param tags object
param containerImage string
param sitemapUrl string
param crawlExclude string
param crawlInclude string
param crawlConcurrency int
param crawlStripLines string
param crawlDropSections string
param crawlWaitElement string
param crawlWaitResponse string
param crawlUserAgent string
param crawlHeaderName string
@secure()
param crawlHeaderValue string
param adminPrincipalId string
param adminPrincipalType string
param storageSku string

var suffix = uniqueString(resourceGroup().id)
var compactPrefix = toLower(replace(prefix, '-', ''))
var baseName = '${prefix}-${environmentName}'

var identityName = 'id-${baseName}-crawler'
var storageName = take('st${compactPrefix}${environmentName}${suffix}', 24)
var acrName = take('acr${compactPrefix}${environmentName}${suffix}', 50)
var logName = 'log-${baseName}'
var envName = 'cae-${baseName}'
var jobName = take('caj-${baseName}-crawler', 32)

var useCrawlerHeader = !empty(crawlHeaderName) && !empty(crawlHeaderValue)

var contentContainerName = 'website-content'
var chunksContainerName = 'website-chunks'
var stateContainerName = 'crawl-state'

// Built-in role definition IDs
var roleStorageBlobDataContributor = 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
var roleAcrPull = '7f951dda-4ed3-4680-a7ca-43fe172d538d'

// --------------------------------------------------------------- identity
resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: identityName
  location: location
  tags: tags
}

// --------------------------------------------------------------- storage
resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageName
  location: location
  tags: tags
  kind: 'StorageV2'
  sku: {
    name: storageSku
  }
  properties: {
    accessTier: 'Hot'
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false          // Entra ID only: managed identity / RBAC
    defaultToOAuthAuthentication: true
    publicNetworkAccess: 'Enabled'       // tighten with private endpoints when the env is VNet-integrated
    networkAcls: {
      defaultAction: 'Allow'
      bypass: 'AzureServices'
    }
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storage
  name: 'default'
  properties: {
    // Required for the AI Search indexer's native soft-delete deletion detection
    deleteRetentionPolicy: {
      enabled: true
      days: 7
    }
    containerDeleteRetentionPolicy: {
      enabled: true
      days: 7
    }
  }
}

resource contentContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: contentContainerName
  properties: {
    publicAccess: 'None'
  }
}

resource chunksContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: chunksContainerName
  properties: {
    publicAccess: 'None'
  }
}

resource stateContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: stateContainerName
  properties: {
    publicAccess: 'None'
  }
}

// --------------------------------------------------------------- registry
resource acr 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: acrName
  location: location
  tags: tags
  sku: {
    name: 'Basic'
  }
  properties: {
    adminUserEnabled: false
    publicNetworkAccess: 'Enabled'
  }
}

// --------------------------------------------------------------- RBAC
resource identityBlobContributor 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, identity.id, roleStorageBlobDataContributor)
  scope: storage
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleStorageBlobDataContributor)
  }
}

resource identityAcrPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(acr.id, identity.id, roleAcrPull)
  scope: acr
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleAcrPull)
  }
}

resource adminBlobContributor 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(adminPrincipalId)) {
  name: guid(storage.id, adminPrincipalId, roleStorageBlobDataContributor)
  scope: storage
  properties: {
    principalId: adminPrincipalId
    principalType: adminPrincipalType
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleStorageBlobDataContributor)
  }
}

// --------------------------------------------------------------- logging + environment
resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: logName
  location: location
  tags: tags
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: 30
  }
}

resource containerEnv 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: envName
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
    workloadProfiles: [
      {
        name: 'Consumption'
        workloadProfileType: 'Consumption'
      }
    ]
  }
}

// --------------------------------------------------------------- crawler job (manual trigger)
resource crawlerJob 'Microsoft.App/jobs@2024-03-01' = {
  name: jobName
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identity.id}': {}
    }
  }
  properties: {
    environmentId: containerEnv.id
    workloadProfileName: 'Consumption'
    configuration: {
      triggerType: 'Manual'
      manualTriggerConfig: {
        parallelism: 1
        replicaCompletionCount: 1
      }
      replicaTimeout: 7200          // 2 hours max per run
      replicaRetryLimit: 1
      secrets: useCrawlerHeader ? [
        {
          name: 'crawl-header-value'
          value: crawlHeaderValue
        }
      ] : []
      registries: [
        {
          server: acr.properties.loginServer
          identity: identity.id      // pull with the managed identity, no registry passwords
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'site-crawler'
          image: containerImage
          resources: {
            cpu: json('1.0')
            memory: '2Gi'
          }
          env: concat([
            { name: 'AZURE_CLIENT_ID', value: identity.properties.clientId }   // selects the UAMI for DefaultAzureCredential
            { name: 'SITEMAP_URL', value: sitemapUrl }
            { name: 'STORAGE_ACCOUNT_URL', value: storage.properties.primaryEndpoints.blob }
            { name: 'CONTENT_CONTAINER', value: contentContainerName }
            { name: 'CHUNKS_CONTAINER', value: chunksContainerName }
            { name: 'STATE_CONTAINER', value: stateContainerName }
            { name: 'CRAWL_EXCLUDE', value: crawlExclude }
            { name: 'CRAWL_INCLUDE', value: crawlInclude }
            { name: 'CRAWL_CONCURRENCY', value: string(crawlConcurrency) }
            { name: 'CRAWL_USER_AGENT', value: crawlUserAgent }
            { name: 'CRAWL_STRIP_LINES', value: crawlStripLines }
            { name: 'CRAWL_DROP_SECTIONS', value: crawlDropSections }
            { name: 'CRAWL_WAIT_ELEMENT', value: crawlWaitElement }
            { name: 'CRAWL_WAIT_RESPONSE', value: crawlWaitResponse }
          ], useCrawlerHeader ? [
            { name: 'CRAWL_HEADER_NAME', value: crawlHeaderName }
            { name: 'CRAWL_HEADER_VALUE', secretRef: 'crawl-header-value' }
          ] : [])
        }
      ]
    }
  }
  dependsOn: [
    identityAcrPull
    identityBlobContributor
    contentContainer
    chunksContainer
    stateContainer
  ]
}

output acrName string = acr.name
output acrLoginServer string = acr.properties.loginServer
output jobName string = crawlerJob.name
output storageAccountName string = storage.name
output storageBlobEndpoint string = storage.properties.primaryEndpoints.blob
output contentContainer string = contentContainerName
output chunksContainer string = chunksContainerName
output identityName string = identity.name
output identityPrincipalId string = identity.properties.principalId
output identityClientId string = identity.properties.clientId

// Foundry (AI Services) account, its project and the embedding deployment for site-rag-lab,
// plus the App Insights connection the project uses for tracing, and what the agent
// needs: a chat model deployment, a keyless Azure AI Search connection and Foundry User roles.
// Every value mirrors the resources first created in the portal, so deploying against
// them is a no-op. Change a value here only when you mean to change the live resource.
targetScope = 'resourceGroup'

@description('Region for every resource in this file.')
param location string

@description('Foundry account name (Microsoft.CognitiveServices/accounts, kind AIServices).')
param accountName string

@description('Custom subdomain of the account. Needed for Entra ID (managed identity) auth. Cannot be changed after creation.')
param customSubDomainName string

@description('Foundry project name. Also the account\'s default project.')
param projectName string

@description('Embedding deployment name. The search skillset and vectorizer call this name.')
param embeddingDeploymentName string

@description('Embedding model. The search index expects its 1536-dimension vectors.')
param embeddingModelName string = 'text-embedding-3-small'

@description('Embedding model version. Changing it updates the deployment in place.')
param embeddingModelVersion string = '1'

@description('Deployment SKU.')
param embeddingSkuName string = 'GlobalStandard'

@description('Deployment capacity, in thousands of tokens per minute.')
param embeddingCapacity int = 500

@description('Log Analytics workspace behind App Insights.')
param logAnalyticsName string

@description('Application Insights component connected to the account.')
param appInsightsName string

@description('Name of the account connection to App Insights.')
param appInsightsConnectionName string

@description('Chat model deployment name. The agent definition (agent/agent.json) uses this name.')
param chatDeploymentName string

@description('Chat model name.')
param chatModelName string

@description('Chat model version.')
param chatModelVersion string

@description('Chat deployment SKU.')
param chatSkuName string

@description('Chat deployment capacity, in thousands of tokens per minute.')
param chatCapacity int

@description('Azure AI Search service the agent queries. It is created and deleted per session, but its name and endpoint stay the same, so the connection can be permanent.')
param searchServiceName string

@description('Name of the project connection to Azure AI Search.')
param searchConnectionName string

@description('Object ID of the person who builds and tests the agent. Gets Foundry User on the account. Empty to skip.')
param userPrincipalId string = ''

// Built-in role: Foundry User (formerly Azure AI User). Data-plane access to agents, models and connections.
var foundryUserRoleId = '53ca6127-db72-4b80-b1b0-d745d6d5456d'

// ---------------------------------------------------------------------------
// Foundry account, project and deployment
// ---------------------------------------------------------------------------

resource account 'Microsoft.CognitiveServices/accounts@2026-09-01' = {
  name: accountName
  location: location
  kind: 'AIServices'
  sku: {
    name: 'S0'
  }
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    customSubDomainName: customSubDomainName
    publicNetworkAccess: 'Enabled'
    networkAcls: {
      defaultAction: 'Allow'
      ipRules: []
      virtualNetworkRules: []
    }
    disableLocalAuth: false
    allowProjectManagement: true
    defaultProject: projectName
    associatedProjects: [
      projectName
    ]
    storedCompletionsDisabled: false
    a365LoggingEnabled: true
  }
}

resource project 'Microsoft.CognitiveServices/accounts/projects@2026-09-01' = {
  parent: account
  name: projectName
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    displayName: projectName
    description: 'Default project created with the resource'
  }
}

// Writes to an account's children are serialised (dependsOn) because the
// service rejects concurrent updates to the same account.
resource embedding 'Microsoft.CognitiveServices/accounts/deployments@2026-09-01' = {
  parent: account
  name: embeddingDeploymentName
  sku: {
    name: embeddingSkuName
    capacity: embeddingCapacity
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: embeddingModelName
      version: embeddingModelVersion
    }
    versionUpgradeOption: 'OnceNewDefaultVersionAvailable'
    raiPolicyName: 'Microsoft.DefaultV2'
  }
  dependsOn: [
    project
  ]
}

// ---------------------------------------------------------------------------
// Monitoring: App Insights (workspace-based) and its connection to the account
// ---------------------------------------------------------------------------

resource logAnalytics 'Microsoft.OperationalInsights/workspaces@2025-07-01' = {
  name: logAnalyticsName
  location: location
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: 30
    features: {
      enableLogAccessUsingOnlyResourcePermissions: true
    }
    workspaceCapping: {
      dailyQuotaGb: -1
    }
    publicNetworkAccessForIngestion: 'Enabled'
    publicNetworkAccessForQuery: 'Enabled'
  }
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: appInsightsName
  location: location
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: logAnalytics.id
    IngestionMode: 'LogAnalytics'
    RetentionInDays: 90
    publicNetworkAccessForIngestion: 'Enabled'
    publicNetworkAccessForQuery: 'Enabled'
  }
}

// The connection string is read from App Insights at deploy time, so it is never stored in the repo.
resource appInsightsConnection 'Microsoft.CognitiveServices/accounts/connections@2026-09-01' = {
  parent: account
  name: appInsightsConnectionName
  properties: {
    category: 'AppInsights'
    target: appInsights.id
    // The live connection uses ProjectManagedIdentity, which the service accepts but
    // Bicep's type definitions for this API version don't list yet.
    #disable-next-line BCP036
    authType: 'ProjectManagedIdentity'
    isSharedToAll: true // the service sets true on create, so match it
    isDefault: true
    useWorkspaceManagedIdentity: false
    peRequirement: 'NotRequired'
    metadata: {
      ApiType: 'Azure'
      ResourceId: appInsights.id
      ApplicationInsightsConnectionString: appInsights.properties.ConnectionString
    }
  }
  dependsOn: [
    embedding
  ]
}

// ---------------------------------------------------------------------------
// Agent: chat model, search connection, roles
// ---------------------------------------------------------------------------

resource chat 'Microsoft.CognitiveServices/accounts/deployments@2026-09-01' = {
  parent: account
  name: chatDeploymentName
  sku: {
    name: chatSkuName
    capacity: chatCapacity
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: chatModelName
      version: chatModelVersion
    }
    versionUpgradeOption: 'NoAutoUpgrade' // keep the model fixed for comparable evaluation runs
    raiPolicyName: 'Microsoft.DefaultV2'
  }
  dependsOn: [
    appInsightsConnection
  ]
}

// Keyless: the agent's Azure AI Search tool calls search with the project's managed identity.
// The search service may not exist while this is deployed; the connection only stores its endpoint.
resource searchConnection 'Microsoft.CognitiveServices/accounts/projects/connections@2026-09-01' = {
  parent: project
  name: searchConnectionName
  properties: {
    category: 'CognitiveSearch'
    target: 'https://${searchServiceName}.search.windows.net'
    authType: 'AAD'
    isSharedToAll: false
  }
  dependsOn: [
    chat
  ]
}

resource projectFoundryUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(account.id, project.id, foundryUserRoleId)
  scope: account
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', foundryUserRoleId)
    principalId: project.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

resource userFoundryUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(userPrincipalId)) {
  name: guid(account.id, userPrincipalId, foundryUserRoleId)
  scope: account
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', foundryUserRoleId)
    principalId: userPrincipalId
    principalType: 'User'
  }
}

// ---------------------------------------------------------------------------
// Outputs
// ---------------------------------------------------------------------------

output accountEndpoint string = account.properties.endpoint
output openAiEndpoint string = 'https://${customSubDomainName}.openai.azure.com/'
output projectEndpoint string = project.properties.endpoints['AI Foundry API']
output embeddingDeploymentName string = embedding.name
output chatDeploymentName string = chat.name
output searchConnectionId string = searchConnection.id
output projectPrincipalId string = project.identity.principalId

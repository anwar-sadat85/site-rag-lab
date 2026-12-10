// Azure AI Search (Basic) for site-rag-lab, plus the role assignments around it:
// its own identity reads Blob content and calls the Foundry embedding model, and the
// Foundry project identity (agent tool) and the signed-in user (evaluation) query the index.
targetScope = 'resourceGroup'

@description('Region for the search service. Keep it the same as storage and Foundry.')
param location string = 'australiaeast'

@description('Globally unique search service name.')
param searchServiceName string

@description('Storage account holding the crawler Markdown output.')
param storageAccountName string

@description('Resource group of the storage account.')
param storageResourceGroup string

@description('Foundry (AI Services) account hosting the embedding deployment.')
param foundryAccountName string

@description('Resource group of the Foundry account.')
param foundryResourceGroup string

@description('Foundry project whose managed identity the agent\'s Azure AI Search tool uses.')
param foundryProjectName string

@description('Object ID of the person running the evaluation scripts. Gets Search Index Data Reader. Empty to skip.')
param userPrincipalId string = ''

// Built-in roles on the search service.
var searchIndexDataContributorRoleId = '8ebe5a00-799e-43f5-93ac-243d3dce84a7'
var searchServiceContributorRoleId = '7ca78c08-252a-4471-8644-bb5ff32d4ba0'
var searchIndexDataReaderRoleId = '1407120a-92aa-4202-b7e9-c0e197c71c8f'

// Looked up rather than configured: the project's principal ID changes whenever
// Foundry is torn down and redeployed, so a stored value would go stale.
resource foundryProject 'Microsoft.CognitiveServices/accounts/projects@2026-09-01' existing = {
  name: '${foundryAccountName}/${foundryProjectName}'
  scope: resourceGroup(foundryResourceGroup)
}

resource search 'Microsoft.Search/searchServices@2023-11-01' = {
  name: searchServiceName
  location: location
  sku: {
    name: 'basic'
  }
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    replicaCount: 1
    partitionCount: 1
    hostingMode: 'default'
    publicNetworkAccess: 'enabled'
    semanticSearch: 'free'
    authOptions: {
      aadOrApiKey: {
        aadAuthFailureMode: 'http401WithBearerChallenge'
      }
    }
  }
}

module storageRole 'modules/storage-blob-reader.bicep' = {
  name: 'search-storage-blob-reader'
  scope: resourceGroup(storageResourceGroup)
  params: {
    storageAccountName: storageAccountName
    principalId: search.identity.principalId
  }
}

module foundryRole 'modules/foundry-openai-user.bicep' = {
  name: 'search-foundry-openai-user'
  scope: resourceGroup(foundryResourceGroup)
  params: {
    foundryAccountName: foundryAccountName
    principalId: search.identity.principalId
  }
}

// The agent's Azure AI Search tool queries the index with the Foundry project's managed identity.
// These two roles are what the Foundry docs require for keyless access.
// Assignments scoped to the service are deleted with it, so down.ps1 needs no cleanup for them.
resource projectIndexDataContributor 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(search.id, foundryProject.id, searchIndexDataContributorRoleId)
  scope: search
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', searchIndexDataContributorRoleId)
    principalId: foundryProject.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

resource projectServiceContributor 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(search.id, foundryProject.id, searchServiceContributorRoleId)
  scope: search
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', searchServiceContributorRoleId)
    principalId: foundryProject.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

// Lets eval/run-retrieval query the index with your Entra ID sign-in instead of a key.
resource userIndexDataReader 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(userPrincipalId)) {
  name: guid(search.id, userPrincipalId, searchIndexDataReaderRoleId)
  scope: search
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', searchIndexDataReaderRoleId)
    principalId: userPrincipalId
    principalType: 'User'
  }
}

output searchEndpoint string = 'https://${search.name}.search.windows.net'
output searchPrincipalId string = search.identity.principalId

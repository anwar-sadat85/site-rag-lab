// Azure AI Search (Basic) for site-rag-lab, plus the two role assignments
// its managed identity needs: read Blob content, call the Foundry embedding model.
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

output searchEndpoint string = 'https://${search.name}.search.windows.net'
output searchPrincipalId string = search.identity.principalId

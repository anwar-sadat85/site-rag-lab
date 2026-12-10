// Foundry resources for site-rag-lab: the resource group and everything in foundry.bicep.
// Deployed with foundry/scripts/deploy.ps1, torn down with down.ps1. search/ never touches it.
targetScope = 'subscription'

@description('Resource group holding the Foundry resources.')
param resourceGroupName string

@description('Region for the resource group and every resource in it.')
param location string

@description('Foundry account name.')
param accountName string

@description('Custom subdomain of the account. Cannot be changed after creation.')
param customSubDomainName string

@description('Foundry project name.')
param projectName string

@description('Embedding deployment name.')
param embeddingDeploymentName string

@description('Log Analytics workspace behind App Insights.')
param logAnalyticsName string

@description('Application Insights component connected to the account.')
param appInsightsName string

@description('Name of the account connection to App Insights.')
param appInsightsConnectionName string

@description('Chat model deployment name used by the agent.')
param chatDeploymentName string

@description('Chat model name.')
param chatModelName string

@description('Chat model version.')
param chatModelVersion string

@description('Chat deployment SKU.')
param chatSkuName string

@description('Chat deployment capacity, in thousands of tokens per minute.')
param chatCapacity int

@description('Azure AI Search service name (stable, even though search is recreated per session).')
param searchServiceName string

@description('Name of the project connection to Azure AI Search.')
param searchConnectionName string

@description('Object ID of the person who builds and tests the agent (Foundry User). Empty to skip.')
param userPrincipalId string = ''

// No tags: the existing group has none.
resource rg 'Microsoft.Resources/resourceGroups@2025-04-01' = {
  name: resourceGroupName
  location: location
}

module foundry 'foundry.bicep' = {
  name: 'site-rag-foundry-resources'
  scope: rg
  params: {
    location: location
    accountName: accountName
    customSubDomainName: customSubDomainName
    projectName: projectName
    embeddingDeploymentName: embeddingDeploymentName
    logAnalyticsName: logAnalyticsName
    appInsightsName: appInsightsName
    appInsightsConnectionName: appInsightsConnectionName
    chatDeploymentName: chatDeploymentName
    chatModelName: chatModelName
    chatModelVersion: chatModelVersion
    chatSkuName: chatSkuName
    chatCapacity: chatCapacity
    searchServiceName: searchServiceName
    searchConnectionName: searchConnectionName
    userPrincipalId: userPrincipalId
  }
}

output accountEndpoint string = foundry.outputs.accountEndpoint
output openAiEndpoint string = foundry.outputs.openAiEndpoint
output projectEndpoint string = foundry.outputs.projectEndpoint
output embeddingDeploymentName string = foundry.outputs.embeddingDeploymentName
output chatDeploymentName string = foundry.outputs.chatDeploymentName
output searchConnectionId string = foundry.outputs.searchConnectionId
output projectPrincipalId string = foundry.outputs.projectPrincipalId

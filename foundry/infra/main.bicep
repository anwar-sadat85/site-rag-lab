// Permanent Foundry resources for site-rag-lab: the resource group and everything in foundry.bicep.
// Deployed rarely, with foundry/scripts/deploy.ps1. Independent of search/, which never touches it.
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
  }
}

output accountEndpoint string = foundry.outputs.accountEndpoint
output openAiEndpoint string = foundry.outputs.openAiEndpoint
output projectEndpoint string = foundry.outputs.projectEndpoint
output embeddingDeploymentName string = foundry.outputs.embeddingDeploymentName

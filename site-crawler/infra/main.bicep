// ---------------------------------------------------------------------------
// site-rag-lab / site-crawler
// Subscription-scope entry point: creates the resource group and deploys all
// crawler resources into it.
//
//   az deployment sub create --subscription <sub-id> --location australiaeast \
//     --template-file infra/main.bicep --parameters infra/main.dev.bicepparam
// ---------------------------------------------------------------------------
targetScope = 'subscription'

@description('Short workload prefix used in resource names.')
@maxLength(12)
param prefix string = 'srl'

@description('Environment name, e.g. dev, test, prod.')
@allowed([ 'dev', 'test', 'prod' ])
param environmentName string = 'dev'

@description('Azure region for all resources.')
param location string = 'australiaeast'

@description('Resource group name. Defaults to rg-<prefix>-crawler-<env>.')
param resourceGroupName string = 'rg-${prefix}-crawler-${environmentName}'

@description('Container image for the crawler job. Leave as the placeholder on the first deployment (before the image is built), then pass <acr>.azurecr.io/site-crawler:<tag>.')
param containerImage string = 'mcr.microsoft.com/k8se/quickstart-jobs:latest'

@description('Sitemap URL to crawl.')
param sitemapUrl string

@description('Optional regex of URLs to skip.')
param crawlExclude string = '/(search|login|logout|cart|checkout|account)'

@description('Optional regex: only crawl matching URLs.')
param crawlInclude string = ''

@description('Optional regex: whole lines matching it are removed from extracted page text (site logo/header leftovers).')
param crawlStripLines string = ''

@description('Optional regex: sections whose heading matches it are removed from extracted page text (shared footers).')
param crawlDropSections string = ''

@description('Optional regex on the page HTML: when it matches, wait for a response matching crawlWaitResponse before reading the page.')
param crawlWaitElement string = ''

@description('Optional regex on response URLs; see crawlWaitElement.')
param crawlWaitResponse string = ''

@description('Parallel browser pages per run.')
@minValue(1)
@maxValue(16)
param crawlConcurrency int = 4

@description('User agent the crawler sends (match this in the Cloudflare/WAF skip rule).')
param crawlUserAgent string = 'SiteRagLab-Crawler/1.0 (+https://anwar.nz)'

@description('Optional request header name for a WAF/Cloudflare skip rule, e.g. X-Crawler-Token. Leave empty to disable.')
param crawlHeaderName string = ''

@secure()
@description('Secret value for crawlHeaderName. Stored as a Container Apps secret. Pass on the command line, never commit it.')
param crawlHeaderValue string = ''

@description('Object ID of a user or group to grant Storage Blob Data Contributor (for browsing content in the portal). Leave empty to skip.')
param adminPrincipalId string = ''

@description('Principal type of adminPrincipalId.')
@allowed([ 'User', 'Group' ])
param adminPrincipalType string = 'User'

@description('Storage redundancy.')
@allowed([ 'Standard_LRS', 'Standard_ZRS' ])
param storageSku string = 'Standard_LRS'

@description('Tags applied to every resource.')
param tags object = {
  workload: 'site-rag-lab'
  component: 'site-crawler'
  environment: environmentName
  managedBy: 'bicep'
}

resource rg 'Microsoft.Resources/resourceGroups@2024-03-01' = {
  name: resourceGroupName
  location: location
  tags: tags
}

module crawler 'modules/crawler.bicep' = {
  name: 'site-crawler-${environmentName}'
  scope: rg
  params: {
    prefix: prefix
    environmentName: environmentName
    location: location
    tags: tags
    containerImage: containerImage
    sitemapUrl: sitemapUrl
    crawlExclude: crawlExclude
    crawlInclude: crawlInclude
    crawlConcurrency: crawlConcurrency
    crawlStripLines: crawlStripLines
    crawlDropSections: crawlDropSections
    crawlWaitElement: crawlWaitElement
    crawlWaitResponse: crawlWaitResponse
    crawlUserAgent: crawlUserAgent
    crawlHeaderName: crawlHeaderName
    crawlHeaderValue: crawlHeaderValue
    adminPrincipalId: adminPrincipalId
    adminPrincipalType: adminPrincipalType
    storageSku: storageSku
  }
}

output resourceGroupName string = rg.name
output acrName string = crawler.outputs.acrName
output acrLoginServer string = crawler.outputs.acrLoginServer
output jobName string = crawler.outputs.jobName
output storageAccountName string = crawler.outputs.storageAccountName
output storageBlobEndpoint string = crawler.outputs.storageBlobEndpoint
output contentContainer string = crawler.outputs.contentContainer
output chunksContainer string = crawler.outputs.chunksContainer
output identityName string = crawler.outputs.identityName
output identityPrincipalId string = crawler.outputs.identityPrincipalId
output identityClientId string = crawler.outputs.identityClientId

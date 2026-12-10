# Settings for deploy.ps1. Names only: no keys or secrets belong here.
# Copy this file to config.ps1 (git-ignored) and replace every <...> value.
# deploy.ps1 refuses to run while one is left.
$Config = @{
    Subscription              = '<subscription name or id>'
    Location                  = 'australiaeast'
    ResourceGroup             = '<resource group, e.g. rg-site-rag-lab>'

    # Foundry account, project and embedding deployment
    AccountName               = '<Foundry account name>'
    CustomSubDomainName       = '<custom subdomain; usually the account name>'
    ProjectName               = '<Foundry project name>'
    EmbeddingDeployment       = 'text-embedding-3-small'

    # Monitoring the project uses. The portal names these with a random suffix.
    LogAnalyticsName          = '<Log Analytics workspace name>'
    AppInsightsName           = '<Application Insights name>'
    AppInsightsConnectionName = '<account connection name, e.g. appinsights-xxxxxxxxxxxxx>'

    # Agent: chat model deployment and the keyless Azure AI Search connection
    ChatDeployment            = 'gpt-5.4-mini'
    ChatModel                 = 'gpt-5.4-mini'
    ChatModelVersion          = '2026-03-17'
    ChatSku                   = 'GlobalStandard'
    ChatCapacity              = 100          # thousands of tokens per minute
    SearchServiceName         = '<search service name; same as search/scripts/config.ps1>'
    SearchConnectionName      = 'srch-site-rag-lab'
}

$unset = $Config.GetEnumerator() | Where-Object { "$($_.Value)" -match '^<.*>$' } | ForEach-Object { $_.Key }
if ($unset) { throw "Fill in these values in config.ps1 first: $($unset -join ', ')" }

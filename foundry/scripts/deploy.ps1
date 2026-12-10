# Previews (default) or applies the Foundry deployment in foundry/infra/main.bicep.
# Usage (from anywhere):
#   .\foundry\scripts\deploy.ps1           # what-if only; changes nothing
#   .\foundry\scripts\deploy.ps1 -Apply    # what-if, ask for confirmation, then deploy
# Always incremental: this script never deletes anything. Teardown is down.ps1.
# Works in Windows PowerShell 5.1 and PowerShell 7.
param(
    [switch]$Apply
)
$ErrorActionPreference = 'Stop'

$configPath = Join-Path $PSScriptRoot 'config.ps1'
if (-not (Test-Path $configPath)) {
    throw "Missing $configPath. Copy config.sample.ps1 to config.ps1 and fill it in."
}
. $configPath
$c = $Config
$template = Join-Path (Split-Path $PSScriptRoot -Parent) 'infra\main.bicep'

# Runs az and stops the script on a non-zero exit code. az prints its own error to stderr.
# Output is streamed, not captured, so what-if's coloured diff shows as it runs.
function Invoke-Az {
    & az @args
    if ($LASTEXITCODE -ne 0) { throw "az $($args[0..2] -join ' ') failed (exit $LASTEXITCODE)" }
}

Invoke-Az account set --subscription $c.Subscription
$sub = & az account show --query "[name, id]" -o tsv
if ($LASTEXITCODE -ne 0) { throw 'az account show failed' }
Write-Host "Subscription: $($sub -join ' / ')"

# A soft-deleted account with the same name blocks the deployment until it is purged.
$deleted = & az cognitiveservices account list-deleted `
    --query "[?name=='$($c.AccountName)' && location=='$($c.Location)'].name" -o tsv
if ($LASTEXITCODE -ne 0) { throw 'az cognitiveservices account list-deleted failed' }
if ($deleted) {
    throw ("Foundry account $($c.AccountName) is soft-deleted (from an earlier delete), so it can't be " +
        "created again yet. Run .\foundry\scripts\down.ps1 to purge it, then rerun this script.")
}

# The signed-in person gets Foundry User on the account, to build and test the agent.
$userId = & az ad signed-in-user show --query id -o tsv
if ($LASTEXITCODE -ne 0 -or -not $userId) { throw 'Could not read the signed-in user (az ad signed-in-user show).' }

$deployArgs = @(
    '--location', $c.Location,
    '--name', 'site-rag-foundry',
    '--template-file', $template,
    '--parameters',
        "resourceGroupName=$($c.ResourceGroup)",
        "location=$($c.Location)",
        "accountName=$($c.AccountName)",
        "customSubDomainName=$($c.CustomSubDomainName)",
        "projectName=$($c.ProjectName)",
        "embeddingDeploymentName=$($c.EmbeddingDeployment)",
        "logAnalyticsName=$($c.LogAnalyticsName)",
        "appInsightsName=$($c.AppInsightsName)",
        "appInsightsConnectionName=$($c.AppInsightsConnectionName)",
        "chatDeploymentName=$($c.ChatDeployment)",
        "chatModelName=$($c.ChatModel)",
        "chatModelVersion=$($c.ChatModelVersion)",
        "chatSkuName=$($c.ChatSku)",
        "chatCapacity=$($c.ChatCapacity)",
        "searchServiceName=$($c.SearchServiceName)",
        "searchConnectionName=$($c.SearchConnectionName)",
        "userPrincipalId=$userId"
)

Write-Host "What-if for $($c.ResourceGroup) in $($c.Location):"
Invoke-Az deployment sub what-if @deployArgs

if (-not $Apply) {
    Write-Host ''
    Write-Host 'What-if only; nothing was changed. Run with -Apply to deploy.'
    return
}

Write-Host ''
$answer = Read-Host 'Apply these changes? Type yes to continue'
if ($answer -ne 'yes') {
    Write-Host 'Cancelled. Nothing was changed.'
    return
}

# Subscription-scope deployments are always incremental; resources missing from the
# template are left alone, never deleted.
Invoke-Az deployment sub create @deployArgs --query properties.outputs -o json

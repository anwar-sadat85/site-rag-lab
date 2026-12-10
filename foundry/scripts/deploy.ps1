# Previews (default) or applies the permanent Foundry deployment in foundry/infra/main.bicep.
# Usage (from anywhere):
#   .\foundry\scripts\deploy.ps1           # what-if only; changes nothing
#   .\foundry\scripts\deploy.ps1 -Apply    # what-if, ask for confirmation, then deploy
# Always incremental: this script never deletes anything, including the resource group.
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
        "appInsightsConnectionName=$($c.AppInsightsConnectionName)"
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

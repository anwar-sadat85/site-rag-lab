# Tears down the Foundry deployment: deletes the resource group, then purges the
# soft-deleted Foundry account so the next deploy.ps1 can reuse its name and subdomain.
# Usage (from anywhere):  .\foundry\scripts\down.ps1
# Run .\search\scripts\down.ps1 first if search is up: it calls this account.
# Safe to rerun. If the group is already gone (e.g. deleted in the portal), it only purges.
# Works in Windows PowerShell 5.1 and PowerShell 7.
$ErrorActionPreference = 'Stop'

$configPath = Join-Path $PSScriptRoot 'config.ps1'
if (-not (Test-Path $configPath)) {
    throw "Missing $configPath. Copy config.sample.ps1 to config.ps1 and fill it in."
}
. $configPath
$c = $Config

# Runs az, returns its output, and stops the script on a non-zero exit code.
function Invoke-Az {
    $out = & az @args
    if ($LASTEXITCODE -ne 0) { throw "az $($args[0..2] -join ' ') failed (exit $LASTEXITCODE)" }
    return $out
}

Invoke-Az account set --subscription $c.Subscription
$sub = Invoke-Az account show --query "[name, id]" -o tsv
Write-Host "Subscription: $($sub -join ' / ')"

# 1. Delete the resource group, after confirmation.
if ((Invoke-Az group exists -n $c.ResourceGroup) -eq 'true') {
    Write-Host "Resources in $($c.ResourceGroup):"
    Invoke-Az resource list -g $c.ResourceGroup --query "[].{name:name, type:type}" -o table | Write-Host
    Write-Host ''
    Write-Host "This deletes the resource group and everything in it, then purges the Foundry account."
    Write-Host 'Anything stored in the Foundry project (agents, threads, files) is lost for good.'
    $answer = Read-Host "Type the resource group name ($($c.ResourceGroup)) to continue"
    if ($answer -ne $c.ResourceGroup) {
        Write-Host 'Cancelled. Nothing was deleted.'
        return
    }
    Write-Host "Deleting resource group $($c.ResourceGroup) (a few minutes)..."
    Invoke-Az group delete -n $c.ResourceGroup --yes
} else {
    Write-Host "Resource group $($c.ResourceGroup) not found; checking for a soft-deleted account to purge."
}

# 2. Purge the soft-deleted account. Without this its name is blocked for 48 hours.
$deleted = Invoke-Az cognitiveservices account list-deleted `
    --query "[?name=='$($c.AccountName)' && location=='$($c.Location)'].name" -o tsv
if ($deleted) {
    Write-Host "Purging soft-deleted Foundry account $($c.AccountName)..."
    Invoke-Az cognitiveservices account purge -l $c.Location -g $c.ResourceGroup -n $c.AccountName
    Write-Host 'Purged.'
} else {
    Write-Host "No soft-deleted account named $($c.AccountName); nothing to purge."
}

# The Log Analytics workspace is soft-deleted too, but that does not block a redeploy:
# recreating it with the same name within 14 days recovers it.
Write-Host "Done. Redeploy with .\foundry\scripts\deploy.ps1 -Apply"

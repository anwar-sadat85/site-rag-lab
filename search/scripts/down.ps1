# Removes the search service's role assignments, then deletes the search resource group.
# Storage, Foundry, their resource group(s) and the crawler are never modified.
# Usage (from anywhere):  .\search\scripts\down.ps1
# Works in Windows PowerShell 5.1 and PowerShell 7.
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\config.ps1"
$c = $Config

function Invoke-Az {
    $out = & az @args
    if ($LASTEXITCODE -ne 0) { throw "az $($args[0..1] -join ' ') failed (exit $LASTEXITCODE)" }
    return $out
}

$sub = Invoke-Az account show --query "[name, id]" -o tsv
Write-Host "Subscription: $($sub -join ' / ')"

if ((Invoke-Az group exists -n $c.SearchResourceGroup) -ne 'true') {
    Write-Host "Resource group $($c.SearchResourceGroup) not found. Nothing to do."
    return
}

# 1. Remove the role assignments while the identity still exists, so no "Unknown" orphans remain.
#    `list` (rather than `show`) returns nothing instead of failing if the service is already gone.
$principalId = Invoke-Az search service list -g $c.SearchResourceGroup `
    --query "[?name=='$($c.SearchServiceName)'].identity.principalId | [0]" -o tsv
if ($principalId) {
    $scopes = @(
        (Invoke-Az storage account show -n $c.StorageAccountName -g $c.StorageResourceGroup --query id -o tsv),
        (Invoke-Az cognitiveservices account show -n $c.FoundryAccountName -g $c.FoundryResourceGroup --query id -o tsv)
    )
    foreach ($scope in $scopes) {
        $ids = @(Invoke-Az role assignment list --scope $scope --query "[?principalId=='$principalId'].id" -o tsv)
        foreach ($id in $ids | Where-Object { $_ }) {
            Write-Host "Removing role assignment $id"
            Invoke-Az role assignment delete --ids $id
        }
    }
} else {
    Write-Host "Search service $($c.SearchServiceName) not found in $($c.SearchResourceGroup); no role assignments to remove."
}

# 2. Delete the search resource group (it holds only the search service). Waits until done.
Write-Host "Deleting resource group $($c.SearchResourceGroup) (a few minutes)..."
Invoke-Az group delete -n $c.SearchResourceGroup --yes

# 3. Confirm nothing is left billing.
$remaining = az resource list --resource-type Microsoft.Search/searchServices --query "length(@)" -o tsv
Write-Host "Done. Search services remaining in subscription: $remaining"
if ($remaining.Count -gt 0) {
    Write-Warning "Search services still in this subscription: $($remaining -join ', ')"
} else {
    Write-Host "Done. No search services remain in the subscription."
}

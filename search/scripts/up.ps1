# Creates the search service and its role assignments, pushes the search objects,
# then runs the indexer and waits for it to finish.
# Usage (from anywhere):  .\search\scripts\up.ps1
# Works in Windows PowerShell 5.1 and PowerShell 7.
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\config.ps1"
$c = $Config
$root = Split-Path $PSScriptRoot -Parent          # the search/ folder
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

# Runs az and stops the script on a non-zero exit code. az prints its own error to stderr.
function Invoke-Az {
    $out = & az @args
    if ($LASTEXITCODE -ne 0) { throw "az $($args[0..1] -join ' ') failed (exit $LASTEXITCODE)" }
    return $out
}

$sub = Invoke-Az account show --query "[name, id]" -o tsv
Write-Host "Subscription: $($sub -join ' / ')"

# 1. Resource group and Bicep deployment
Write-Host "Creating resource group $($c.SearchResourceGroup) in $($c.Location)..."
Invoke-Az group create -n $c.SearchResourceGroup -l $c.Location -o none

# The signed-in person gets Search Index Data Reader, for eval/run-retrieval.
$userId = Invoke-Az ad signed-in-user show --query id -o tsv

Write-Host "Deploying search service and role assignments (a few minutes)..."
Invoke-Az deployment group create `
    -g $c.SearchResourceGroup `
    -n 'site-rag-search' `
    -f "$root\infra\search.bicep" `
    -p location=$($c.Location) `
       searchServiceName=$($c.SearchServiceName) `
       storageAccountName=$($c.StorageAccountName) `
       storageResourceGroup=$($c.StorageResourceGroup) `
       foundryAccountName=$($c.FoundryAccountName) `
       foundryResourceGroup=$($c.FoundryResourceGroup) `
       foundryProjectName=$($c.FoundryProjectName) `
       userPrincipalId=$userId `
    -o none

# 2. Values for the ${...} placeholders in search/*.json
$storageId = Invoke-Az storage account show -n $c.StorageAccountName -g $c.StorageResourceGroup --query id -o tsv
$subdomain = Invoke-Az cognitiveservices account show -n $c.FoundryAccountName -g $c.FoundryResourceGroup --query properties.customSubDomainName -o tsv
if (-not $subdomain) { throw "Foundry account $($c.FoundryAccountName) has no custom subdomain; managed identity auth needs one." }
$tokens = [ordered]@{
    '${STORAGE_RESOURCE_ID}'  = $storageId
    '${CONTAINER_NAME}'       = $c.ContainerName
    '${FOUNDRY_ENDPOINT}'     = "https://$subdomain.openai.azure.com"
    '${EMBEDDING_DEPLOYMENT}' = $c.EmbeddingDeployment
    '${EMBEDDING_MODEL}'      = $c.EmbeddingModel
    '${PREFIX}'               = $c.Prefix
}

# The admin key is held in memory only: never written to disk or printed.
$searchKey = Invoke-Az search admin-key show --service-name $c.SearchServiceName -g $c.SearchResourceGroup --query primaryKey -o tsv
$endpoint = "https://$($c.SearchServiceName).search.windows.net"
$headers = @{ 'api-key' = $searchKey }
$api = $c.SearchApiVersion

# Calls the Search REST API and surfaces the service's error body on failure.
function Invoke-Search($method, $path, $body) {
    $params = @{ Method = $method; Uri = "$endpoint/$($path)?api-version=$api"; Headers = $headers }
    if ($body) {
        $params.ContentType = 'application/json; charset=utf-8'
        $params.Body = [Text.Encoding]::UTF8.GetBytes($body)
    }
    try { return Invoke-RestMethod @params }
    catch {
        $code = $null
        if ($_.Exception.Response) { $code = [int]$_.Exception.Response.StatusCode }
        $err = New-Object Exception("$method $path failed ($code): $($_.ErrorDetails.Message)")
        $err.Data['StatusCode'] = $code
        throw $err
    }
}

function Get-Definition($file) {
    $body = Get-Content "$root\$file" -Raw -Encoding UTF8
    foreach ($t in $tokens.GetEnumerator()) { $body = $body.Replace($t.Key, $t.Value) }
    if ($body -match '\$\{[A-Z_]+\}') { throw "$file still contains placeholder $($Matches[0])" }
    return $body
}

function Put-SearchObject($collection, $file) {
    $body = Get-Definition $file
    $name = ($body | ConvertFrom-Json).name
    Write-Host "  PUT $collection/$name"
    Invoke-Search 'Put' "$collection/$name" $body | Out-Null
    return $name
}

# Role assignments can take several minutes to apply to the search identity.
$permissionPattern = '401|403|Forbidden|Unauthorized|AuthorizationPermissionMismatch|AuthorizationFailure|PermissionDenied|not authorized|lacks the required'
$maxAttempts = 5
$retryDelay = 60

# 3. Push definitions in dependency order.
Write-Host "Creating search objects..."
Put-SearchObject 'datasources' 'datasource.json' | Out-Null
Put-SearchObject 'indexes'     'index.json'      | Out-Null
Put-SearchObject 'skillsets'   'skillset.json'   | Out-Null

# Creating an indexer checks the data source connection, so this PUT can itself hit a 403.
# Creating it also starts its first run.
$indexer = $null
for ($attempt = 1; -not $indexer; $attempt++) {
    try { $indexer = Put-SearchObject 'indexers' 'indexer.json' }
    catch {
        if ($_.Exception.Message -notmatch $permissionPattern -or $attempt -ge $maxAttempts) { throw }
        Write-Host "  Storage role not active yet (attempt $attempt/$maxAttempts). Retrying in $($retryDelay)s..."
        Start-Sleep -Seconds $retryDelay
    }
}

# Waits for a run that started after $previousStart and returns its result.
function Wait-IndexerRun($previousStart) {
    $deadline = (Get-Date).AddMinutes(30)
    while ($true) {
        Start-Sleep -Seconds 10
        $last = (Invoke-Search 'Get' "indexers/$indexer/status").lastResult
        $isNew = $last -and "$($last.startTime)" -ne "$previousStart"
        if ($isNew -and $last.status -ne 'inProgress') { return $last }
        if ($isNew) { Write-Host "  Indexing: $($last.itemsProcessed) processed, $($last.itemsFailed) failed..." }
        if ((Get-Date) -gt $deadline) { throw "Indexer did not finish within 30 minutes." }
    }
}

# Starts a fresh full run. 409 means a run is already in progress, which is fine.
function Start-IndexerRun {
    Invoke-Search 'Post' "indexers/$indexer/reset" | Out-Null
    try { Invoke-Search 'Post' "indexers/$indexer/run" | Out-Null }
    catch { if ($_.Exception.Data['StatusCode'] -ne 409) { throw } }
}

# 4. Wait for the run; on a permission error, wait and rerun.
$previousStart = (Invoke-Search 'Get' "indexers/$indexer/status").lastResult.startTime
if ($previousStart) {
    # The indexer existed from an earlier up: its last result is old, so start a new run.
    Start-IndexerRun
}
for ($attempt = 1; $attempt -le $maxAttempts; $attempt++) {
    $last = Wait-IndexerRun $previousStart

    if ($last.status -eq 'success') {
        Write-Host ""
        Write-Host "Indexer succeeded: $($last.itemsProcessed) docs processed, $($last.itemsFailed) failed."
        Write-Host "Search endpoint:   $endpoint"
        Write-Host "Index:             $($c.Prefix)-index"
        return
    }

    $msg = (@($last.errorMessage) + @($last.errors | ForEach-Object { "$($_.errorMessage) $($_.details)" })) -join ' | '
    if ($msg -notmatch $permissionPattern -or $attempt -ge $maxAttempts) {
        throw "Indexer finished with status '$($last.status)' ($($last.itemsProcessed) processed, $($last.itemsFailed) failed): $msg"
    }
    Write-Host "  Permission error, role assignments probably not active yet (attempt $attempt/$maxAttempts). Rerunning in $($retryDelay)s..."
    Start-Sleep -Seconds $retryDelay
    $previousStart = $last.startTime
    Start-IndexerRun
}

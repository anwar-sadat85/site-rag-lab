# Shared settings for up.ps1 and down.ps1. Names only: no keys or secrets belong here.
# Replace every <...> value before running. Both scripts refuse to run while one is left.
# The subscription is whatever `az account show` points at.
$Config = @{
    Location             = 'australiaeast'

    # Search: created by up.ps1, deleted completely by down.ps1.
    # This resource group must hold nothing but the search service.
    SearchResourceGroup  = 'rg-site-rag-lab-search'
    SearchServiceName    = 'srch-site-rag-lab-anwar'   # globally unique, lowercase

    # Existing, permanent resources. The scripts only read these (and add/remove
    # the search identity's role assignments on them); they are never modified or deleted.
    StorageResourceGroup = 'rg-srl-crawler-dev'
    StorageAccountName   = 'stsrldevsflzlijjqz4ia'
    ContainerName        = 'website-chunks'      # the crawler's search-ready chunks (JSON)
    FoundryResourceGroup = 'rg-site-rag-lab'
    FoundryAccountName   = 'fdy-site-rag-lab-anwar'
    FoundryProjectName   = 'rg-site-rag-lab-proj'      # its identity gets query roles on search (agent tool)
    EmbeddingDeployment  = 'text-embedding-3-small'   # deployment name in Foundry
    EmbeddingModel       = 'text-embedding-3-small'   # model name; must produce 1536 dims

    # Prefix for the data source, index, skillset and indexer names (${PREFIX} in search/*.json)
    Prefix               = 'site-rag'

    # Search REST API version used to push the JSON definitions (GA).
    SearchApiVersion = '2026-04-01'
}

$unset = $Config.GetEnumerator() | Where-Object { "$($_.Value)" -match '^<.*>$' } | ForEach-Object { $_.Key }
if ($unset) { throw "Fill in these values in config.ps1 first: $($unset -join ', ')" }

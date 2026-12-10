# search

Azure AI Search over the crawler's Markdown, built from code: Basic tier, system-assigned managed identity, integrated chunking and vectorisation (`text-embedding-3-small` on Foundry), and the free semantic ranker. Basic bills by the hour, so `up` creates the service and a populated index, and `down` deletes it completely when it's idle.

There are no keys in the repo. The search service reads Blob Storage and calls Foundry with its managed identity. `up.ps1` fetches the admin key at runtime and keeps it in memory only.

`search.bicep` also grants access to the index:

- **Foundry project identity:** Search Index Data Contributor and Search Service Contributor. The agent's Azure AI Search tool queries the index with this identity, through the keyless `srch-site-rag-lab` project connection. The roles are the ones the Foundry docs require. The template looks up the project's principal ID (`FoundryProjectName` in `config.ps1`) instead of storing it, because it changes each time Foundry is redeployed.
- **You (whoever runs `up.ps1`):** Search Index Data Reader, so `eval/run-retrieval.ps1` can query with your Entra ID sign-in.

These assignments are scoped to the search service, so they're deleted with it, and `down.ps1` needs no extra cleanup for them.

## Layout

```
search/
├── datasource.json / index.json / skillset.json / indexer.json   # REST definitions, ${...} placeholders
├── infra/
│   ├── search.bicep                      # search service + role assignment modules
│   └── modules/
│       ├── storage-blob-reader.bicep     # Storage Blob Data Reader, scoped to the storage RG
│       └── foundry-openai-user.bicep     # Cognitive Services OpenAI User, scoped to the Foundry RG
└── scripts/
    ├── config.ps1                        # all names, no secrets
    ├── up.ps1
    └── down.ps1
```

`up.ps1` fills in these placeholders: `${STORAGE_RESOURCE_ID}`, `${CONTAINER_NAME}`, `${FOUNDRY_ENDPOINT}`, `${EMBEDDING_DEPLOYMENT}`, `${EMBEDDING_MODEL}` and `${PREFIX}`. It creates a data source, an index, a skillset and an indexer, named `<prefix>-datasource`, `<prefix>-index`, `<prefix>-skillset` and `<prefix>-indexer`.

## Prerequisites

- Azure CLI with Bicep (`az upgrade`, `az bicep upgrade`), then `az login` and `az account set --subscription <id>`.
- **Owner** or **User Access Administrator / RBAC Administrator** on the storage and Foundry resources, because the template creates role assignments there. You also need Contributor on the subscription to create the search resource group.
- The crawler's storage account and container, and a Foundry account with a custom subdomain and a `text-embedding-3-small` deployment. These are permanent, and the scripts never change them.
- `Microsoft.Search` registered on the subscription (`az provider register -n Microsoft.Search`).

## Configure

Edit [scripts/config.ps1](scripts/config.ps1) and replace every `<...>` value. Both scripts refuse to run while a placeholder is left.

- `SearchResourceGroup` must be a group used **only** for search, because `down` deletes it.
- `SearchServiceName` must be globally unique.
- `StorageResourceGroup`, `StorageAccountName` and `ContainerName` are the crawler's (`website-content`).
- `FoundryResourceGroup`, `FoundryAccountName`, `EmbeddingDeployment` and `EmbeddingModel` are the Foundry resource, its embedding deployment and the model name.

## Run

```powershell
.\search\scripts\up.ps1     # ~5-10 min: RG, Bicep, objects, indexer run
.\search\scripts\down.ps1   # removes role assignments, deletes the RG, checks nothing is left
```

New role assignments can take a few minutes to apply. If the indexer hits a 403/401, `up` waits 60 s, then resets and reruns it, up to 5 attempts. Running `up` again is safe: every step is create-or-update, and the indexer gets a fresh full run.

`down` removes the search identity's role assignments from the storage and Foundry scopes before deleting the resource group, so no "Unknown" principals are left behind. The role modules leave two deployment-history entries (`search-storage-blob-reader`, `search-foundry-openai-user`) in the permanent resource groups. They cost nothing and are overwritten on the next `up`.

## Test a hybrid + semantic query

The query below runs keyword (BM25) and vector search together. The index's vectorizer embeds the query text at query time. The semantic ranker then reranks the top results and returns captions and an answer.

```powershell
. .\search\scripts\config.ps1
$key = az search admin-key show --service-name $Config.SearchServiceName -g $Config.SearchResourceGroup --query primaryKey -o tsv
$uri = "https://$($Config.SearchServiceName).search.windows.net/indexes/$($Config.Prefix)-index/docs/search?api-version=$($Config.SearchApiVersion)"
Invoke-RestMethod -Method Post -Uri $uri -Headers @{ 'api-key' = $key } -ContentType 'application/json' -InFile .\query.json |
    Select-Object -ExpandProperty value | Select-Object '@search.rerankerScore', title, @{ n = 'chunk'; e = { $_.chunk.Substring(0, 150) } }
```

`query.json`:

```json
{
  "search": "Do I need to book huts on the Milford Track?",
  "vectorQueries": [
    { "kind": "text", "text": "Do I need to book huts on the Milford Track?", "fields": "text_vector", "k": 50 }
  ],
  "queryType": "semantic",
  "semanticConfiguration": "site-rag-semantic-config",
  "captions": "extractive",
  "answers": "extractive|count-3",
  "select": "title, chunk",
  "top": 5
}
```

If you change `Prefix`, change `semanticConfiguration` to match (`<prefix>-semantic-config`). You can also leave it out, because it's the index default.

## TODO

- **Duplicate pages:** the crawler writes some pages more than once, which gives duplicate chunks. Fix this in the crawler.
- **Heading-aware chunking:** `SplitSkill` currently cuts fixed 2000-character pages with 500 overlap. Split on Markdown headings instead.
- **Front matter to fields:** map `url`, `title`, `description`, `lastmod` and `section` from the YAML front matter to index fields, so answers can cite the source URL. `title` currently comes from the blob file name, and the front matter is indexed as part of the chunk text.

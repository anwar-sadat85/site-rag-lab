# foundry

The permanent Microsoft Foundry resources the lab depends on, written as code. These resources were first created by hand in the portal. The Bicep describes them exactly as they are, so a deployment against the live resources changes nothing.

Search is created and deleted for each study session. Foundry is different: it stays, and you deploy it rarely and separately. `search/scripts/down.ps1` never touches it.

## What it manages

| Resource | Name | Notes |
|---|---|---|
| Resource group | `rg-site-rag-lab` | australiaeast, no tags |
| Foundry account | `fdy-site-rag-lab-anwar` | `AIServices`, S0, custom subdomain, system-assigned identity, public network access, project management enabled |
| Foundry project | `rg-site-rag-lab-proj` | The account's default project, system-assigned identity |
| Model deployment | `text-embedding-3-small` | `text-embedding-3-small` version 1, GlobalStandard, capacity 500 (500K TPM), upgrades when a new default version is available |
| Log Analytics workspace | `log-fdy-site-rag-lab-anwar-rjeulqqhjlnp4` | PerGB2018, 30-day retention |
| Application Insights | `appi-fdy-site-rag-lab-anwar-4330` | Workspace-based, 90-day retention |
| Account connection | `appinsights-syxruiuerrqjw` | Links App Insights to the account; the project inherits it for tracing |

The monitoring resources are included because the project uses them through the App Insights connection. The connection string is read from App Insights at deploy time, so it never appears in the repo.

**Not managed:** the portal also created an action group, **Application Insights Smart Detection** (Global, Monitoring Contributor and Monitoring Reader role receivers). Nothing in the account or project references it, so it is left out. It stays in the resource group, and this deployment doesn't touch it.

## Layout

```
foundry/
├── infra/
│   ├── main.bicep        # subscription scope: resource group + module
│   └── foundry.bicep     # account, project, deployment, monitoring, connection
└── scripts/
    ├── config.sample.ps1 # template; copy to config.ps1
    ├── config.ps1        # real names (git-ignored)
    └── deploy.ps1        # what-if by default; -Apply to deploy
```

## Configure

Copy `scripts/config.sample.ps1` to `scripts/config.ps1` and replace every `<...>` value. It holds the subscription, resource group, region and resource names only, with no keys. `deploy.ps1` refuses to run while a placeholder is left.

## Preview and apply

```powershell
.\foundry\scripts\deploy.ps1          # what-if only; changes nothing
.\foundry\scripts\deploy.ps1 -Apply   # what-if, asks you to type yes, then deploys
```

The script runs `az account set` for the configured subscription and stops on any `az` error. It uses a subscription-scope deployment (`az deployment sub`), which is always incremental: resources that aren't in the template are left alone. It never deletes anything, including the resource group.

Against the current resources, what-if reports `Modify` on five resources, but every listed property is noise, not a real change:

- Read-only status fields that the service returns but a template can't set: account `a365Status`, deployment `currentCapacity` and `deploymentState`, project `kind`, `endpoints`, `internalId` and `isDefault`, connection `group` and `peStatus`.
- The connection's `ApplicationInsightsConnectionString`, shown as an unresolved `reference(...)`. It resolves to the same value at deploy time.
- App Insights `Flow_Type` and `Request_Source`. The service adds these defaults to every request and doesn't return them.

If what-if ever shows something else (a `Create`, a `Delete`, or a change to the model, version, SKU or capacity), fix the Bicep to match the live resource before applying. Changing the model version, SKU or capacity updates the deployment in place; it is never recreated.

## Cost and deletion

Nothing here bills while idle. The account is pay-per-token, and Log Analytics and App Insights bill only for the data they ingest.

Don't delete the account. A deleted Foundry account goes into soft-delete, and its name and custom subdomain can't be reused until it is purged (`az cognitiveservices account purge`). Search uses this subdomain to call the embedding deployment with its managed identity.

## Dependency from search/

The search index's vector field and vectorizer expect **1536-dimension** embeddings from `text-embedding-3-small`. `search/scripts/config.ps1` refers to this account (`FoundryAccountName`, `FoundryResourceGroup`) and deployment (`EmbeddingDeployment`, `EmbeddingModel`). If you change the model or deployment name here, change the search index and config to match, or indexing and queries will fail.

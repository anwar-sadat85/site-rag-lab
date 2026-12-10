# foundry

The Microsoft Foundry resources the lab depends on, written as code. They were first created by hand in the portal. The Bicep matches them exactly, so deploying while they exist changes nothing, and deploying after a teardown rebuilds them.

Foundry has its own scripts, separate from search: `deploy.ps1` to create or update it, and `down.ps1` to tear it down. `search/scripts/down.ps1` never touches it.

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
| Chat deployment | `gpt-5.4-mini` | `gpt-5.4-mini` version 2026-03-17, GlobalStandard, capacity 100; auto-upgrade off so evaluation runs stay comparable. Used by the agent in [`agent/`](../agent/) |
| Project connection | `srch-site-rag-lab` | Azure AI Search (`CognitiveSearch`), keyless (`AAD`), target `https://srch-site-rag-lab-anwar.search.windows.net`. The search service comes and goes with `search/scripts/up.ps1`/`down.ps1`; its name and endpoint don't change, so the connection stays |
| Role assignments | Foundry User | On the account, for the project's managed identity and for whoever runs `deploy.ps1` (to build and test the agent) |

The monitoring resources are included because the project uses them through the App Insights connection. The connection string is read from App Insights at deploy time, so it never appears in the repo.

**Not managed:** the original portal setup also created an action group, **Application Insights Smart Detection**. Nothing in the account or project referenced it, so it's left out, and deployments from this Bicep don't create it.

## Layout

```
foundry/
├── infra/
│   ├── main.bicep        # subscription scope: resource group + module
│   └── foundry.bicep     # account, project, deployment, monitoring, connection
└── scripts/
    ├── config.sample.ps1 # template; copy to config.ps1
    ├── config.ps1        # real names (git-ignored)
    ├── deploy.ps1        # what-if by default; -Apply to deploy
    └── down.ps1          # delete the resource group, then purge the account
```

## Configure

Copy `scripts/config.sample.ps1` to `scripts/config.ps1` and replace every `<...>` value. It holds the subscription, resource group, region and resource names only, with no keys. Both scripts refuse to run while a placeholder is left.

## Preview and apply

```powershell
.\foundry\scripts\deploy.ps1          # what-if only; changes nothing
.\foundry\scripts\deploy.ps1 -Apply   # what-if, asks you to type yes, then deploys
```

The script runs `az account set` for the configured subscription and stops on any `az` error. It uses a subscription-scope deployment (`az deployment sub`), which is always incremental: resources that aren't in the template are left alone. It never deletes anything, including the resource group. If the account is still soft-deleted from an earlier teardown, it stops and tells you to run `down.ps1` to purge it.

After a teardown, what-if shows all seven resources as `+ Create`. While they exist, what-if reports `Modify` on five of them, but every listed property is noise, not a real change:

- Read-only status fields that the service returns but a template can't set: account `a365Status`, deployment `currentCapacity` and `deploymentState`, project `kind`, `endpoints`, `internalId` and `isDefault`, connection `group` and `peStatus`.
- The connection's `ApplicationInsightsConnectionString`, shown as an unresolved `reference(...)`. It resolves to the same value at deploy time.
- App Insights `Flow_Type` and `Request_Source`. The service adds these defaults to every request and doesn't return them.

If what-if ever shows something else (a `Create`, a `Delete`, or a change to the model, version, SKU or capacity), fix the Bicep to match the live resource before applying. Changing the model version, SKU or capacity updates the deployment in place; it is never recreated.

## Tear down

```powershell
.\search\scripts\down.ps1    # first, if search is up: it calls this account
.\foundry\scripts\down.ps1   # asks you to type the group name, deletes it, then purges the account
```

Use `down.ps1` rather than deleting the group in the portal. A deleted Foundry account goes into soft-delete for 48 hours, and its name and custom subdomain can't be reused until it's purged, so `deploy.ps1` would fail. `down.ps1` purges it straight after the delete. If you've already deleted the group in the portal, run `down.ps1` anyway: it finds the soft-deleted account and only purges it.

Purging is permanent. Anything stored in the Foundry project (agents, threads, files) is lost. The Log Analytics workspace is soft-deleted too, but that doesn't block a redeploy: recreating it with the same name within 14 days recovers it.

Nothing here bills while idle anyway. The account is pay-per-token, and Log Analytics and App Insights bill only for the data they ingest. So tearing down is for a clean slate, not to save money.

## Dependency from search/

The search index's vector field and vectorizer expect **1536-dimension** embeddings from `text-embedding-3-small`. `search/scripts/config.ps1` refers to this account (`FoundryAccountName`, `FoundryResourceGroup`) and deployment (`EmbeddingDeployment`, `EmbeddingModel`). If you change the model or deployment name here, change the search index and config to match, or indexing and queries will fail.

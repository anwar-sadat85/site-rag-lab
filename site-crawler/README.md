# site-crawler

Crawls a website (by default DOC's Great Walks pages) from its `sitemap.xml` with Playwright (headless Chromium). Each page is converted to clean Markdown with YAML front matter and written to Azure Blob Storage. The crawler also splits each page into search-ready chunks at its headings and writes them as JSON to a second container, which Azure AI Search / Foundry IQ indexes.

It runs as an **Azure Container Apps Job** with a **manual trigger** and uses a **user-assigned managed identity**. There are no keys or passwords anywhere:

| Identity needs | Granted by Bicep |
|---|---|
| Pull the image from ACR | `AcrPull` on the registry |
| Read/write/delete Markdown + state blobs | `Storage Blob Data Contributor` on the storage account |

## Layout

```
site-crawler/
├── Dockerfile
├── requirements.txt
├── src/
│   ├── crawl_to_blob.py          # the crawler
│   └── chunking.py               # splits Markdown at headings, drops repeated sections
├── tests/                        # python -m unittest discover -s tests
├── infra/
│   ├── main.bicep                # subscription scope: resource group + module
│   ├── main.dev.bicepparam       # per-environment parameters
│   └── modules/crawler.bicep     # identity, storage, ACR, logs, CAE, job, RBAC
└── scripts/
    ├── deploy.sh                 # deploy infra -> build image in ACR -> deploy job with image
    └── run-crawl.sh              # manually start a crawl
```

## Azure resources

| Resource | Name (dev) | Notes |
|---|---|---|
| Resource group | `rg-srl-crawler-dev` | |
| User-assigned managed identity | `id-srl-dev-crawler` | Used by the job (`AZURE_CLIENT_ID` env var) |
| Storage account | `stsrldev<unique>` | Shared-key access **disabled**, TLS 1.2, blob + container soft delete (7 days) |
| Blob containers | `website-content`, `website-chunks`, `crawl-state` | Markdown for people; chunks for the index; crawler state. Index only `website-chunks` |
| Container registry | `acrsrldev<unique>` | Basic, admin user disabled |
| Log Analytics workspace | `log-srl-dev` | 30-day retention |
| Container Apps environment | `cae-srl-dev` | Consumption workload profile |
| Container Apps Job | `caj-srl-dev-crawler` | Manual trigger, 1 vCPU / 2 GiB, 2 h timeout, 1 retry |

## Prerequisites

- Azure CLI 2.61+ (`az upgrade`). Bicep is bundled (`az bicep upgrade`).
- On the target subscription: **Owner**, or **Contributor + User Access Administrator / Role Based Access Control Administrator**. The template creates role assignments.
- Resource providers registered once per subscription:
  ```bash
  for p in Microsoft.App Microsoft.ContainerRegistry Microsoft.OperationalInsights Microsoft.Storage Microsoft.ManagedIdentity; do
    az provider register --namespace $p --subscription <subscription-id>; done
  ```

## Deploy

1. Set `sitemapUrl` (and optionally `adminPrincipalId`) in `infra/main.dev.bicepparam`.
2. Validate, then deploy:

```bash
cd site-crawler
az bicep build --file infra/main.bicep          # compile/lint

# What-if (first time: placeholder image)
az deployment sub what-if --subscription <subscription-id> --location australiaeast \
  --template-file infra/main.bicep --parameters infra/main.dev.bicepparam

./scripts/deploy.sh <subscription-id> dev australiaeast
```

`deploy.sh` does three things:

1. **First run only:** deploys everything with a public placeholder image, because the registry must exist before you can push to it.
2. Builds the image in ACR with `az acr build`, so no local Docker is needed. Tags: git short SHA + `latest`.
3. Redeploys the Bicep with the new image tag, so the template stays the source of truth.

The subscription is passed with `--subscription` (`az account set`), not as a template parameter. A subscription-scoped template always deploys into the subscription the CLI is pointed at.

## Run a crawl

```bash
./scripts/run-crawl.sh dev
# or directly
az containerapp job start -g rg-srl-crawler-dev -n caj-srl-dev-crawler
az containerapp job execution list -g rg-srl-crawler-dev -n caj-srl-dev-crawler -o table
```

To override settings for a single run (for example, a test crawl of 20 pages):

```bash
az containerapp job start -g rg-srl-crawler-dev -n caj-srl-dev-crawler \
  --image <acr>.azurecr.io/site-crawler:latest \
  --env-vars CRAWL_LIMIT=20
```

Logs: Log Analytics → `ContainerAppConsoleLogs_CL` (filter on `ContainerJobName_s`).

## Configuration (environment variables on the job)

| Variable | Default | Purpose |
|---|---|---|
| `SITEMAP_URL` | from bicepparam | Sitemap or sitemap index |
| `STORAGE_ACCOUNT_URL` | set by Bicep | Blob endpoint |
| `CONTENT_CONTAINER` / `CHUNKS_CONTAINER` / `STATE_CONTAINER` | `website-content` / `website-chunks` / `crawl-state` | |
| `CRAWL_INCLUDE` / `CRAWL_EXCLUDE` | – / login, cart, search… | URL regex filters. Pages stored earlier that `CRAWL_EXCLUDE` now matches are deleted on the next run |
| `CRAWL_CONCURRENCY` | 4 | Parallel browser pages |
| `CRAWL_DELAY` | 0.5 | Seconds between pages per worker |
| `CRAWL_MIN_CHARS` | 200 | Skip near-empty pages |
| `CRAWL_STRIP_LINES` | – | Regex; whole lines matching it are removed (logo/header leftovers) |
| `CRAWL_DROP_SECTIONS` | – | Regex; sections whose heading matches it are removed, with their sub-sections (shared footers) |
| `CRAWL_WAIT_ELEMENT` / `CRAWL_WAIT_RESPONSE` | – | Regexes. When a page's HTML matches the first, the crawler waits for a response whose URL matches the second, and fails the page if it never comes. For content loaded after the page opens, such as DOC's track alerts |
| `CRAWL_LIMIT` | 0 (all) | Crawl only the first N URLs; deletes are skipped |
| `CRAWL_MAX_DELETE_RATIO` | 0.2 | Refuse to delete if more than this fraction of pages vanished |
| `CRAWL_IGNORE_ROBOTS` | false | Ignore robots.txt / meta noindex |
| `CRAWL_USER_AGENT` | `SiteRagLab-Crawler/1.0 (...)` | User agent; match it in the WAF rule |
| `CRAWL_HEADER_NAME` / `CRAWL_HEADER_VALUE` | – | Secret header for a Cloudflare/WAF skip rule. Sent **only** to the sitemap's host. The value is a Container Apps secret (`crawlHeaderValue` Bicep param) |
| `AZURE_CLIENT_ID` | set by Bicep | Selects the managed identity |

## Chunks

Each page becomes one JSON file in `website-chunks`: an array of records with `chunk_id`, `parent_id`, `url`, `title`, `heading`, `description`, `lastmod` and `chunk`, matching the fields in `search/index.json`.

- A chunk never crosses a level-2 heading. Smaller sections are joined up to 2,000 characters; longer ones are cut between paragraphs or table rows, without overlap.
- Every chunk starts with the page's URL (`url:` line), its title and the headings it sits under. Foundry's agent search tool doesn't pass the `url` field to the model, so the address has to be in the text.
- When every line of a chunk also appears on a page below it (a track page repeats its `fees-and-bookings/` page), only the copy on the more specific page is kept. The log reports these as `chunks_repeated`.
- PDFs and Office files are stored in `website-content` but not chunked, so they aren't indexed.

## Local development

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && playwright install chromium

# Dry run to a local folder (no Azure)
python src/crawl_to_blob.py --sitemap https://<site>/sitemap.xml --local-dir ./out --limit 20

# Against the real storage account with your own identity (needs adminPrincipalId set in the bicepparam)
az login
python src/crawl_to_blob.py --sitemap https://<site>/sitemap.xml \
  --account-url https://<storage>.blob.core.windows.net --limit 20
```

## Next steps

- Azure AI Search + Foundry IQ knowledge source over `website-chunks`. Grant the search service's identity `Storage Blob Data Reader`. Configure the native soft-delete deletion detection policy so removed pages leave the index.
- Change the trigger from `Manual` to `Schedule` (cron) once the crawl is stable.
- Private networking (VNet-integrated environment, private endpoints for storage/ACR) if required by security review.

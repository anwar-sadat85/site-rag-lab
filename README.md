# site-rag-lab

Personal self-study lab: crawl an openly licensed website, index it with Azure AI Search, and build a grounded Q&A agent on Microsoft Foundry.

| Component | Description |
|---|---|
| [`site-crawler/`](site-crawler/) | Container Apps Job that crawls a site from its `sitemap.xml` and writes Markdown to Blob Storage for indexing |
| [`foundry/`](foundry/) | Foundry account, project, `text-embedding-3-small` and `gpt-5.4-mini` deployments and the keyless search connection, as Bicep with a what-if-first deploy script and a teardown script |
| [`search/`](search/) | Azure AI Search (Basic) from Bicep + REST definitions, with `up`/`down` scripts so it only bills while in use |
| [`agent/`](agent/) | Foundry agent as code: instructions, definition (Azure AI Search tool, hybrid + semantic, top 5) and an idempotent deploy script |
| [`eval/`](eval/) | Baseline evaluation: end-to-end runs through the agent, and retrieval-only runs against the index |

Planned: Foundry IQ knowledge base, ingestion tuning (chunking, Markdown clean-up), and a chat widget + backend.

## Run order

```powershell
.\foundry\scripts\deploy.ps1 -Apply        # once, or after a Foundry teardown
.\search\scripts\up.ps1                    # each session
.\agent\scripts\deploy-agent.ps1           # after foundry deploy, or when agent/ changes
.\eval\run-retrieval.ps1 -Label baseline   # retrieval only
.\eval\run-eval.ps1 -Label baseline        # end to end through the agent
.\search\scripts\down.ps1                  # end of session
```

## Architecture

![site-rag-lab architecture: crawler, Foundry and search resource groups, with ingestion and search flows](architecture/site-search-architecture.drawio.png)

- **Ingestion (I1–I5):** the crawler job scrapes the site and stores Markdown in Blob Storage. The search indexer fetches the Markdown, chunks it and embeds it with `text-embedding-3-small`, then writes chunks and vectors to the index.
- **Search (S1–S4):** a query is embedded with the same model, then runs as hybrid (keyword + vector) search with semantic reranking, and the top results are returned.
- Every service-to-service call uses a managed identity, so no keys are stored anywhere.

The diagram source is [architecture/site-search-architecture.drawio](architecture/site-search-architecture.drawio). Edit it in draw.io, then re-export the PNG.

## Content source and attribution

The default source is the New Zealand Department of Conservation website (www.doc.govt.nz), limited to the Great Walks track pages. DOC content is Crown copyright, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Source: Department of Conservation. Every indexed page keeps its source URL so answers can cite and link back to it. Images and design elements are not collected.

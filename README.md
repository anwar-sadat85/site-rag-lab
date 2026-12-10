# site-rag-lab

Personal self-study lab: crawl an openly licensed website, index it with Azure AI Search, and build a grounded Q&A agent on Microsoft Foundry.

| Component | Description |
|---|---|
| [`site-crawler/`](site-crawler/) | Container Apps Job that crawls a site from its `sitemap.xml` and writes Markdown to Blob Storage for indexing |
| [`foundry/`](foundry/) | Permanent Foundry account, project and `text-embedding-3-small` deployment, as Bicep with a what-if-first deploy script |
| [`search/`](search/) | Azure AI Search (Basic) from Bicep + REST definitions, with `up`/`down` scripts so it only bills while in use |

Planned: search index + Foundry IQ knowledge base, an agent with topic guardrails, and a chat widget + backend.

## Architecture

![site-rag-lab architecture: crawler, Foundry and search resource groups, with ingestion and search flows](architecture/site-search-architecture.drawio.png)

- **Ingestion (I1–I5):** the crawler job scrapes the site and stores Markdown in Blob Storage. The search indexer fetches the Markdown, chunks it and embeds it with `text-embedding-3-small`, then writes chunks and vectors to the index.
- **Search (S1–S4):** a query is embedded with the same model, then runs as hybrid (keyword + vector) search with semantic reranking, and the top results are returned.
- Every service-to-service call uses a managed identity, so no keys are stored anywhere.

The diagram source is [architecture/site-search-architecture.drawio](architecture/site-search-architecture.drawio). Edit it in draw.io, then re-export the PNG.

## Content source and attribution

The default source is the New Zealand Department of Conservation website (www.doc.govt.nz), limited to the Great Walks track pages. DOC content is Crown copyright, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Source: Department of Conservation. Every indexed page keeps its source URL so answers can cite and link back to it. Images and design elements are not collected.

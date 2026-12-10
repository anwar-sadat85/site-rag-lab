# site-rag-lab

Personal self-study lab: crawl an openly licensed website, index it with Azure AI Search, and build a grounded Q&A agent on Microsoft Foundry.

| Component | Description |
|---|---|
| [`site-crawler/`](site-crawler/) | Container Apps Job that crawls a site from its `sitemap.xml` and writes Markdown to Blob Storage for indexing |
| [`foundry/`](foundry/) | Permanent Foundry account, project and `text-embedding-3-small` deployment, as Bicep with a what-if-first deploy script |
| [`search/`](search/) | Azure AI Search (Basic) from Bicep + REST definitions, with `up`/`down` scripts so it only bills while in use |

Planned: search index + Foundry IQ knowledge base, an agent with topic guardrails, and a chat widget + backend.

## Content source and attribution

The default source is the New Zealand Department of Conservation website (www.doc.govt.nz), limited to the Great Walks track pages. DOC content is Crown copyright, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Source: Department of Conservation. Every indexed page keeps its source URL so answers can cite and link back to it. Images and design elements are not collected.

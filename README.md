# site-rag-lab

Personal self-study lab: crawl an openly licensed website, index it with Foundry IQ (Azure AI Search), and build a grounded Q&A agent on Microsoft Foundry.

| Component | Description |
|---|---|
| [`site-crawler/`](site-crawler/) | Container Apps Job that crawls a site from its `sitemap.xml` and writes Markdown to Blob Storage for indexing |
| [`foundry/`](foundry/) | Foundry account, project, `text-embedding-3-small` and `gpt-5.4-mini` deployments and the keyless search connection, as Bicep with a what-if-first deploy script and a teardown script |
| [`search/`](search/) | Foundry IQ (Azure AI Search), Basic tier, from Bicep + REST definitions, with `up`/`down` scripts so it only bills while in use |
| [`agent/`](agent/) | Foundry agent as code: instructions, definition (Azure AI Search tool, hybrid + semantic, top 5) and an idempotent deploy script |
| [`eval/`](eval/) | Baseline evaluation: end-to-end runs through the agent, and retrieval-only runs against the index |
| [`paper/`](paper/) | The write-up: setup, method, results and ingestion experiments, versioned with the experiments (work in progress). [Download the latest PDF](https://github.com/anwar-sadat85/site-rag-lab/releases/latest/download/site-rag-lab-paper.pdf) |

Azure AI Search has been renamed Foundry IQ (Azure AI Search). The resource type (`Microsoft.Search/searchServices`), APIs, SDKs and roles keep their Azure AI Search names, so the code here does too.

Planned: a Foundry IQ knowledge base (agentic retrieval), and a chat widget + backend.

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

![site-rag-lab architecture: crawler, Foundry and search resource groups, with ingestion, search and agent query flows](architecture/site-search-architecture.drawio.png)

- **Ingestion (I1–I5):** the crawler job scrapes the site, stores Markdown in Blob Storage and splits each page into chunks at its headings. The search indexer fetches the chunks and embeds them with `text-embedding-3-small`, then writes chunks and vectors to the index.
- **Search (S1–S4):** a query is embedded with the same model, then runs as hybrid (keyword + vector) search with semantic reranking, and the top results are returned. `eval/run-retrieval.ps1` queries the index this way.
- **Agent (A1–A5):** a question goes to the agent (`gpt-5.4-mini` in Foundry Agent Service). The agent writes a search query and sends it to Foundry IQ (Azure AI Search) through its Azure AI Search tool. Search embeds the query, runs the same hybrid search with semantic reranking, and returns the top results. The agent answers from them and cites the source pages. `eval/run-eval.ps1` exercises this path.
- Every service-to-service call uses a managed identity: the crawler job's identity for Blob Storage, the search service's identity for Blob Storage and the embedding model, and the Foundry project's identity for the agent's calls to search. No keys are stored anywhere. The one exception is `search/scripts/up.ps1`, which reads the search admin key at run time to create the index definitions.

The diagram source is [architecture/site-search-architecture.drawio](architecture/site-search-architecture.drawio). Edit it in draw.io, then re-export the PNG. It shows version 0.2; the [v0.1 diagram](architecture/site-search-architecture-v0.1.drawio.png) is kept because the paper's baseline section uses it.

## Content source and attribution

The default source is the New Zealand Department of Conservation website (www.doc.govt.nz), limited to the Great Walks track pages. DOC content is Crown copyright, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Source: Department of Conservation. Every indexed page keeps its source URL so answers can cite and link back to it. Images and design elements are not collected.

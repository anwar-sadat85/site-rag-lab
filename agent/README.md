# agent

The Foundry agent, defined as code so it survives search up/down cycles and Foundry redeploys. It uses the current Foundry agent model (prompt agents with versions, called through the Responses API), not classic Assistants.

| File | What it holds |
|---|---|
| `instructions.md` | System instructions: when to search, answer directly or ask one clarifying question; answer only from retrieved content; cite sources; fixed phrases for "not found" and "out of scope" (the eval detects these) |
| `agent.json` | Name, model deployment (`gpt-5.4-mini`) and the Azure AI Search tool: index `site-rag-index`, `vector_semantic_hybrid`, top 5, through the project connection `srch-site-rag-lab`. `${SEARCH_CONNECTION_ID}` is filled in at deploy time |
| `requirements.txt` | Python packages for `agent/` and `eval/`, installed into the repo's `.venv` on first run |
| `scripts/deploy-agent.ps1` | Entry point. Reads names from `foundry/scripts/config.ps1` and runs `deploy_agent.py` |
| `scripts/deploy_agent.py` | Creates a new agent version only when the definition changed (a SHA-256 of it is stored in the version's metadata) |
| `scripts/common.ps1` | Helpers shared with `eval/`: config loading, project endpoint, `.venv` setup |

The deploy step is Python (`azure-ai-projects` 2.x), wrapped in PowerShell for config. The documented way to create agent versions is the SDK, and the eval needs the Responses API output parsing that the SDK and `openai` package provide.

## Deploy

```powershell
.\agent\scripts\deploy-agent.ps1
```

You need Foundry User on the account; `foundry/scripts/deploy.ps1` grants it to whoever runs it. Running the script again without changes creates nothing. Edit `instructions.md` or `agent.json` and rerun to get a new version.

To try it, open [ai.azure.com](https://ai.azure.com), select the project, then **Agents > site-rag-agent > Playground**. Search must be up (`search/scripts/up.ps1`) for the tool to return anything.

## Model choice

Claude can't be deployed in australiaeast, and Foundry Agent Service doesn't list Claude as a supported agent model. `gpt-5.4-mini` is the newest generally available mini model, it's listed as supporting the Azure AI Search (Foundry IQ) tool, and it's available here as Global Standard. Global Standard means prompts may be processed in any Azure region; data at rest stays in australiaeast.

## Known baseline limitations

These describe the baseline (tag `exp-00-baseline`), where the index schema and chunking were left as they were on purpose. Version 0.2 of the ingestion removes both: every chunk has a real `title`, and its text starts with the page's `url:` line. The address has to be in the text, because the agent's search tool passes the model only the text and title. With the URL only in an index field, the agent invented addresses.

- **No URL field.** The page URL and real title only appear in the YAML front matter at the start of each page's first chunk. When that chunk is retrieved, the agent cites the real title and URL from it. In the first playground test, both URLs it gave were genuine front-matter values. When only later chunks of a page are retrieved, there's no URL to cite.
- **Titles aren't unique.** The index `title` is the blob file name, so many pages share one. For example, every Great Walk has a `fees-and-bookings.md`. The semantic ranker's title field and the agent both see these ambiguous titles.

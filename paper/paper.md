---
title: "Grounded answers from a public website: building and tuning a retrieval-augmented agent on Microsoft Foundry"
subtitle: "A self-study lab using New Zealand's Great Walks pages"
author: "Anwar Sadat"
version: "0.1"
status: "Work in progress"
date: "2026-12-11"
---

> **Status: work in progress, version 0.1.**
> This version covers the setup, the evaluation method and what the baseline shows. The ingestion experiments (section 7) haven't been run yet; their sections are placeholders that later versions fill in.
> Code and results for this version: git tag `paper-v0.1`. Baseline experiment: tag `exp-00-baseline`.

### What changed in this version

- v0.1: first draft. Setup, method, baseline results and the limitations found so far.

---

## 1. Summary

*For everyone. No technical background needed.*

Many organisations want a chat assistant that answers questions from their own website, and answers correctly, with a link to the page it used. This paper describes a small lab that builds such an assistant on Microsoft's cloud, using the Department of Conservation's pages about New Zealand's eleven Great Walks as the content.

The assistant works in two stages. First, the website is copied, cut into short passages and stored in a search index. Then, when someone asks a question, the assistant searches that index, reads the best five passages and writes an answer from them, citing the pages.

Even on a small, well-written website, the first stage turned out to matter as much as the second. The copied website contains the same text several times: some pages are copies of others, a main track page repeats its sub-pages, and every page carries the same footer. When the assistant searches, these copies crowd out other useful passages. In one example, only three of the five passages it read were different. Separately, the page address is only stored at the start of each page, so the assistant can only cite a page if it happens to read that first passage.

The assistant itself behaved well once its instructions were tightened. It searched before answering, asked which track was meant when a question was ambiguous, and said plainly when the pages didn't have the answer, instead of guessing.

The next versions of this paper change one thing at a time in how the website is copied and stored, and measure whether the answers improve.

## 2. Introduction

*In short: the lab asks how much the preparation of website content affects the quality of a grounded assistant, and keeps everything else fixed to find out.*

Retrieval-augmented generation (RAG) is the common pattern for grounded assistants: retrieve relevant passages from your own content, then have a language model answer from them. Most attention goes to the model and the prompt. This lab looks at the other end, *ingestion*: how pages are crawled, converted, split into chunks and indexed, and what that does to retrieval and answers.

The content is the Department of Conservation (DOC) website's pages for the eleven Great Walks, licensed CC BY 4.0. It's a good test case: the pages are well written and consistently structured, they contain exact facts that are easy to get wrong (hut fees, booking rules, seasons), and DOC's own site structure produces the kinds of duplication real websites have.

The lab is deliberately small: 363 indexed chunks. With so little content, the paper is conceptual: it uses five carefully chosen questions as worked examples, each testing a different behaviour, rather than a large benchmark. The aim is to show mechanisms clearly, not to report statistically significant scores.

The questions the paper answers:

1. What limits a baseline RAG agent built with default ingestion settings?
2. Which of those limits come from ingestion, and which from retrieval or the model?
3. Which ingestion changes remove them, and at what cost?

## 3. How it works

*In short: a crawler copies the website into storage, a search service turns it into a searchable index, and an agent searches that index to answer questions. No passwords or keys connect the parts.*

![Architecture: crawler, Foundry and search resource groups, with ingestion, search and agent query flows](../architecture/site-search-architecture.drawio.png)

*Figure 1. The three flows. Blue: ingestion (I1–I5). Black: a direct search, as the retrieval evaluation does it (S1–S4). Orange: a question to the agent (A1–A5).*

**Ingestion.** A crawler runs as a container job, started by hand when the content needs refreshing. It reads the site's sitemap, keeps only the Great Walks track pages, renders each page in a headless browser, converts it to Markdown and stores it in Blob Storage. Each file starts with a small header (front matter) holding the page's URL, title, description and last-modified date.

**Indexing.** Foundry IQ (Azure AI Search) reads the Markdown files, cuts each into chunks of up to 2,000 characters with 500 characters of overlap, turns each chunk into a vector with `text-embedding-3-small`, and stores the chunk text and vector in an index.

**Answering.** A Foundry agent (`gpt-5.4-mini`) receives the question. Its instructions tell it to search before answering any content question. It writes its own search query; the search service runs it as hybrid search (keyword and vector together), reranks the results with the semantic ranker and returns the top five chunks. The agent answers from those chunks only and lists the pages it used.

**Security and cost.** Every service-to-service call uses a managed identity, so no keys are stored. The search service bills by the hour, so it is created at the start of a working session and deleted at the end. Everything is defined as code (Bicep, REST definitions and an agent definition file), so the whole lab can be rebuilt from the repository.

| Component | Baseline setting |
|---|---|
| Content | DOC Great Walks track pages (11 tracks), Markdown with front matter |
| Chunking | Fixed size: 2,000 characters, 500 overlap |
| Embeddings | `text-embedding-3-small`, 1,536 dimensions |
| Index fields | chunk text, vector, title (= file name), parent ID |
| Retrieval | Hybrid (BM25 + vector, k = 50) with semantic reranking, top 5 |
| Agent model | `gpt-5.4-mini` (Global Standard), Foundry Agent Service |

## 4. Method

*In short: ingestion is the variable; everything else is held fixed. Each change is measured twice: once on search alone, once through the agent.*

### 4.1 What is fixed and what varies

The agent's model, instructions and search settings stay the same across experiments. Each experiment changes one ingestion step (crawler, chunking or index schema), re-indexes, and re-runs the same evaluation. The baseline is the state of the lab at tag `exp-00-baseline`.

### 4.2 Two evaluations

Separating retrieval from generation shows where a problem comes from.

- **Retrieval only** (`eval/run-retrieval.ps1`) sends each question straight to the index with the agent's query settings, and records the top five chunks.
- **End to end** (`eval/run-eval.ps1`) sends each question to the agent and records what it did: whether it searched, the query it wrote, the chunks it got back, the answer, the URLs it cited, latency and tokens.

The two can differ even for the same question, because the agent rewrites the question into its own search query.

### 4.3 The questions

Five questions, each testing one behaviour:

| ID | Question | What it tests |
|---|---|---|
| q01 | Do I need to book huts on the Milford Track? | Factual answer with a citation; the answer appears on two pages |
| q02 | How can I be a good manuhiri on the Lake Waikaremoana Great Walk? | Factual answer from one specific page |
| q03 | Where can I park? | Ambiguity: no track named, so the agent should ask which one |
| q04 | Hi! What can you help me with? | Greeting: answer directly, no search |
| q05 | What will an adult pay per night for a Routeburn Track hut in the 2031/32 season? | Unanswerable: the pages only cover 2026/27, so the agent must not guess |

### 4.4 Measures

| Measure | Plain meaning |
|---|---|
| Expected page rank | Where the right page appears in the top five (1 is best). A question can list several acceptable pages. |
| MRR@5 | The average of 1/rank over questions with an expected page: 1.0 means the right page always came first. |
| Distinct pages / distinct texts | Of the five chunks returned, how many come from different pages, and how many have different text. Five of five means no space was wasted on repeats. |
| Outcome | What the agent did: answered, declined (used the fixed "couldn't find" phrase), clarified (asked a question without searching) or error. |
| Cited expected URL | The answer text contains the right page's URL. |

Two design choices matter here. Pages are matched by URL, never by title, because titles in the index are file names and many pages share one (every track has a `fees-and-bookings.md`). And *distinct texts* compares chunk text with the header removed, because a page and its copy have different URLs but identical text: counting pages alone would miss the duplication.

## 5. Baseline results

*In short: search finds the right page, and the agent behaves correctly on all five questions, but a large share of what it reads is repeated text.*

### 5.1 Retrieval only

<!-- table:retrieval:baseline -->
| id | expected rank | distinct pages | distinct texts |
|---|---|---|---|
| q01 | 1 | 3/5 | 4/5 |
| q02 | 1 | 4/5 | 5/5 |
| q03 | n/a | 3/5 | 5/5 |
| q04 | n/a | 5/5 | 3/5 |
| q05 | n/a | 3/5 | 3/5 |

MRR@5: 1.000 (2 questions with an expected page). Mean distinct pages: 3.60 of 5. Mean distinct texts: 4.00 of 5.
Source: `eval/results/20261210T225537Z-baseline-retrieval.jsonl`.
<!-- /table -->

*Table 1. Retrieval only, baseline.*

### 5.2 End to end through the agent

<!-- table:agent:baseline -->
| id | outcome | searched | expected page retrieved (rank) | cited expected URL | distinct pages | distinct texts |
|---|---|---|---|---|---|---|
| q01 | answered | yes | 1 | yes | 3/5 | 3/5 |
| q02 | answered | yes | 1 | yes | 3/5 | 5/5 |
| q03 | clarified | no | n/a | n/a | n/a | n/a |
| q04 | answered | no | n/a | n/a | n/a | n/a |
| q05 | declined | yes | n/a | n/a | 3/5 | 3/5 |

Agent site-rag-agent version 2 (gpt-5.4-mini). Median latency: 3.3 s.
Source: `eval/results/20261210T225510Z-baseline.jsonl`.
<!-- /table -->

*Table 2. End to end, baseline.*

All five behaviours are what the instructions ask for: two cited answers, one clarifying question, one direct reply and one honest decline. For q05 the agent said it couldn't find the 2031/32 price, then gave the 2026/27 price clearly labelled as a different season.

## 6. Limitations found at baseline

*In short: most problems come from how the website was copied and stored, not from the model.*

### 6.1 Repeated content crowds the top five

*Ingestion.* There are three kinds of repetition:

- **Copies of pages.** Each track has an `other-pages/` URL whose content is the same as the main track page. In q01 and q05, two of the five chunks the agent read were exact copies of other chunks in the same list (3 distinct texts of 5).
- **Pages that repeat their sub-pages.** A main track page includes the content of its "fees and bookings", "know before you go" and similar sub-pages. The same facts are therefore indexed at least twice, cut at different points, so they aren't exact copies but still compete for the same slots. In q01, the main Milford page and the fees-and-bookings page received identical reranker scores.
- **Shared footer text.** Every track page ends with the same "Nature needs your help" safety and conservation text. For the greeting q04, retrieval returned five different pages but only three different texts: the footer from four tracks.

For an assistant that reads only five chunks, every repeat is a passage it doesn't see. The *distinct texts* measure counts only exact repeats, so it understates the problem.

### 6.2 Citations depend on which chunk is retrieved

*Ingestion (index schema).* The index has no URL field. A page's URL and real title exist only in the header at the start of its first chunk. The agent can cite a URL only when that first chunk is among the five it reads. Later chunks carry no address at all; the title field holds only the file name.

The agent's built-in citation annotations don't help either: because there's no URL field, they point at the search service's address, not at the page. In the baseline the agent wrote correct URLs into its answers because the first chunks happened to be retrieved.

### 6.3 The agent's query rewriting makes retrieval vary between runs

*Retrieval and model.* The agent doesn't search with the user's words; it writes its own query, slightly different each time. Across three runs of the same agent version, the expected page for q02 came back at rank 1, then 2, then 1. The retrieval-only evaluation, which uses the question text, is therefore the stable measure for comparing ingestion changes; the agent's ranks are supporting evidence.

### 6.4 Instructions decide behaviour more than the model

*Model and prompt.* The first version of the agent's instructions said when to search but didn't insist. In that run the agent answered q01 without searching and listed sources it hadn't retrieved; it answered q03 for one track (Tongariro) instead of asking which; and for q05 it explained the gap without a clear "not found". Rewriting the instructions as an explicit choice on every turn (search, answer directly, or ask one clarifying question) and requiring a fixed sentence when results don't fully answer fixed all three. This is a prompt finding, not an ingestion one, but without it the ingestion experiments couldn't be measured.

### 6.5 Measuring needs care

*Evaluation.* Two early measurement choices were wrong and are corrected in the method above:

- Matching pages by title counted the wrong page whenever titles clashed. Matching by URL, rebuilt from the chunk's internal parent ID, fixed it.
- A single expected page per question penalised retrieval when the answer was also on another page. q01 scored rank 4 with one expected page, although the three chunks above it also answered the question; allowing both pages gives rank 1.

### 6.6 Platform and operations

*Not ingestion, but they shaped the lab.*

- **Model availability by region.** Claude models couldn't be deployed in Australia East and aren't listed as Foundry agent models, so the agent uses `gpt-5.4-mini`.
- **Soft delete.** Deleting a Foundry account keeps it soft-deleted for 48 hours, blocking its name. Teardown therefore purges it explicitly.
- **Role propagation.** New role assignments take minutes to apply; the indexing script retries on permission errors.
- **Hourly billing.** The search service is the only resource that bills while idle, so it's created and deleted each session from code.

## 7. Ingestion experiments

*In short: one change at a time, each measured against the baseline. To come in later versions.*

| # | Change | Limitation targeted | Expected effect | Status |
|---|---|---|---|---|
| E1 | Stop indexing `other-pages/` copies | 6.1 copies | More distinct texts, same or better ranks | Planned (v0.2) |
| E2 | Remove the shared footer from page text | 6.1 footer | Fewer footer chunks in results, especially for general questions | Planned |
| E3 | Map front matter to index fields (URL, title, description, date) | 6.2 citations | Citations for every chunk, meaningful titles for reranking | Planned |
| E4 | Split chunks at Markdown headings instead of fixed sizes | 6.1 sub-page repeats | Chunks that match page sections; fewer half-sections | Planned |
| E5 | Foundry IQ knowledge base (agentic retrieval) instead of a single query | 6.3 query variation | Retrieval-side comparison, holding ingestion fixed | Considered |

Each experiment will get its own subsection: the change, the hypothesis, the results against Tables 1 and 2, and a verdict.

## 8. Discussion

*To come once experiments are run.* Early indications: the baseline's problems are mostly about *what* is indexed, not *how* it is searched. A small, clean site still produced substantial repetition, which suggests that de-duplication and metadata are worth doing before any tuning of chunk sizes or models.

## 9. Conclusion

*To come.*

---

## Appendix A. Reproducing the results

From the repository root, signed in with `az login`:

```powershell
git checkout paper-v0.1
.\foundry\scripts\deploy.ps1 -Apply
.\search\scripts\up.ps1
.\agent\scripts\deploy-agent.ps1
.\eval\run-retrieval.ps1 -Label baseline
.\eval\run-eval.ps1 -Label baseline
.\search\scripts\down.ps1
```

The crawler (`site-crawler/`) only needs re-running if the stored Markdown changes. Each evaluation run writes a `.jsonl` file with every question's full record and a summary in `eval/results/`. Agent answers vary slightly between runs.

## Appendix B. Glossary

| Term | Meaning |
|---|---|
| RAG (retrieval-augmented generation) | Answering with a language model that first retrieves passages from your own content and answers from them. |
| Ingestion | Everything that happens before search: crawling, converting, chunking, embedding and indexing. |
| Chunk | A short passage cut from a page. The index stores and returns chunks, not whole pages. |
| Embedding / vector | A list of numbers representing a text's meaning, so similar meanings can be found even with different words. |
| Hybrid search | Keyword search and vector search run together and their results combined. |
| Semantic reranking | A second model that re-orders the top results by how well they answer the question. |
| Front matter | The header block at the top of each Markdown file, holding the page's URL, title and dates. |
| Managed identity | An identity Azure gives a service, so it can call other services without stored passwords or keys. |
| Foundry IQ (Azure AI Search) | Microsoft's search service, renamed from Azure AI Search. |
| Agentic retrieval | A Foundry IQ feature where a model plans several searches for one question and combines the results. |

## Appendix C. Content attribution

Content: Department of Conservation, www.doc.govt.nz. Crown copyright, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

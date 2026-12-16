---
title: "Grounded answers from a public website: building and tuning a retrieval-augmented agent on Microsoft Foundry"
subtitle: "A self-study lab using New Zealand's Great Walks pages"
author: "Anwar Sadat"
version: "0.2.1"
status: "Work in progress"
date: "2026-12-16"
---

> **Status: work in progress, version 0.2.1.**
> Version 0.2 turns the limitations found in version 0.1 into one set of ingestion improvements (section 7). The improvements are indexed and evaluated (section 7.3). The baseline agent was only recorded once, so the comparison of answers is limited. Version 0.2.1 adds a diagram of the new flow; the results are unchanged.
> Code and results for this version: git tag `paper-v0.2.1`. Baseline experiment: tag `exp-00-baseline`. Improved ingestion: tag `exp-01-ingestion-cleanup`.

### What changed in this version

- v0.2.1: a diagram of the version 0.2 ingestion flow (Figure 2, section 7.1). Figure 1 still shows the baseline. No change to the experiments or results.
- v0.2: the four planned ingestion changes (E1–E4) are made together, as one improvement over the baseline, instead of one per version. Section 6.1 is corrected, section 6.2 is new (headings and track alerts missing from the copy), and the results gain three measures: chunks with a page URL, characters read and repeated text.
- v0.1: first draft. Setup, method, baseline results and the limitations found so far.

---

## 1. Summary

*For everyone. No technical background needed.*

Many organisations want a chat assistant that answers questions from their own website, and answers correctly, with a link to the page it used. This paper describes a small lab that builds such an assistant on Microsoft's cloud, using the Department of Conservation's pages about ten of New Zealand's Great Walks as the content.

The assistant works in two stages. First, the website is copied, cut into short passages and stored in a search index. Then, when someone asks a question, the assistant searches that index, reads the best five passages and writes an answer from them, citing the pages.

Even on a small, well-written website, the first stage turned out to matter as much as the second. The copied website contains the same text several times: some pages are copies of others, a main track page repeats its sub-pages, and most main track pages carry the same footer. When the assistant searches, these copies crowd out other useful passages. In one example, only three of the five passages it read were different. Separately, the page address is only stored at the start of each page, so the assistant can only cite a page if it happens to read that first passage.

The assistant itself behaved well once its instructions were tightened. It searched before answering, asked which track was meant when a question was ambiguous, and said plainly when the pages didn't have the answer, instead of guessing.

This version of the paper uses those findings to improve how the website is copied and stored. The website now takes up 228 passages instead of 363, every passage carries its page's address, and the assistant reads far less repeated text. Its answers were as good as before on four of the five questions. On the fifth, which asks for a price that isn't published yet, it usually said so, but once presented today's price as the answer.

The first attempt made the assistant worse: page addresses were stored where it couldn't see them, and it made some up. Only testing the whole assistant, not just the search, showed this.

## 2. Introduction

*In short: the lab asks how much the preparation of website content affects the quality of a grounded assistant, and keeps everything else fixed to find out.*

Retrieval-augmented generation (RAG) is the common pattern for grounded assistants: retrieve relevant passages from your own content, then have a language model answer from them. Most attention goes to the model and the prompt. This lab looks at the other end, *ingestion*: how pages are crawled, converted, split into chunks and indexed, and what that does to retrieval and answers.

The content is the Department of Conservation (DOC) website's pages for ten of the Great Walks, licensed CC BY 4.0. (The Rakiura Track is missing: its address doesn't follow the pattern the crawler's filter expects. The filter is the same in both versions, so the comparison is fair.) It's a good test case: the pages are well written and consistently structured, they contain exact facts that are easy to get wrong (hut fees, booking rules, seasons), and DOC's own site structure produces the kinds of duplication real websites have.

The lab is deliberately small: 363 indexed chunks at baseline. With so little content, the paper is conceptual: it uses five carefully chosen questions as worked examples, each testing a different behaviour, rather than a large benchmark. The aim is to show mechanisms clearly, not to report statistically significant scores.

The questions the paper answers:

1. What limits a baseline RAG agent built with default ingestion settings?
2. Which of those limits come from ingestion, and which from retrieval or the model?
3. Which ingestion changes remove them, and at what cost?

## 3. How it works

*In short: a crawler copies the website into storage, a search service turns it into a searchable index, and an agent searches that index to answer questions. No passwords or keys connect the parts. This section describes the baseline; section 7 describes what version 0.2 changes.*

![Architecture: crawler, Foundry and search resource groups, with ingestion, search and agent query flows](../architecture/site-search-architecture-v0.1.drawio.png)

*Figure 1. The three flows at baseline. Blue: ingestion (I1–I5). Black: a direct search, as the retrieval evaluation does it (S1–S4). Orange: a question to the agent (A1–A5).*

**Ingestion.** A crawler runs as a container job, started by hand when the content needs refreshing. It reads the site's sitemap, keeps only the Great Walks track pages, renders each page in a headless browser, converts it to Markdown and stores it in Blob Storage. Each file starts with a small header (front matter) holding the page's URL, title, description and last-modified date.

**Indexing.** Foundry IQ (Azure AI Search) reads the Markdown files, cuts each into chunks of up to 2,000 characters with 500 characters of overlap, turns each chunk into a vector with `text-embedding-3-small`, and stores the chunk text and vector in an index.

**Answering.** A Foundry agent (`gpt-5.4-mini`) receives the question. Its instructions tell it to search before answering any content question. It writes its own search query; the search service runs it as hybrid search (keyword and vector together), reranks the results with the semantic ranker and returns the top five chunks. The agent answers from those chunks only and lists the pages it used.

**Security and cost.** Every service-to-service call uses a managed identity, so no keys are stored. The search service bills by the hour, so it is created at the start of a working session and deleted at the end. Everything is defined as code (Bicep, REST definitions and an agent definition file), so the whole lab can be rebuilt from the repository.

| Component | Baseline setting |
|--------------------|----------------------------------------------------------------------|
| Content | DOC Great Walks track pages (10 tracks, 85 pages), Markdown with front matter |
| Chunking | Fixed size: 2,000 characters, 500 overlap |
| Embeddings | `text-embedding-3-small`, 1,536 dimensions |
| Index fields | chunk text, vector, title (= file name), parent ID |
| Retrieval | Hybrid (BM25 + vector, k = 50) with semantic reranking, top 5 |
| Agent model | `gpt-5.4-mini` (Global Standard), Foundry Agent Service |

## 4. Method

*In short: ingestion is the variable; everything else is held fixed. The baseline and the improved version are each measured twice: once on search alone, once through the agent.*

### 4.1 What is fixed and what varies

The agent's model, instructions and search settings stay the same. The baseline evaluation showed what limits the assistant (section 6). Version 0.2 addresses the ingestion limits together: it changes the crawler, the chunking and the index schema, re-indexes, and re-runs the same evaluation. The baseline is the state of the lab at tag `exp-00-baseline`.

Two consequences need stating:

- **The comparison is between two versions, not between four changes.** It can show whether the improved ingestion is better, not how much each change contributed. With five questions, differences between single changes would be weak evidence anyway.
- **The website moved on between the two crawls.** The improved version needs a fresh crawl, and DOC had meanwhile updated some pages (for example track closures and parking rules). The five questions were chosen before this, and the pages that answer them are checked by URL in both versions.

### 4.2 Two evaluations

Separating retrieval from generation shows where a problem comes from.

- **Retrieval only** (`eval/run-retrieval.ps1`) sends each question straight to the index with the agent's query settings, and records the top five chunks.
- **End to end** (`eval/run-eval.ps1`) sends each question to the agent and records what it did: whether it searched, the query it wrote, the chunks it got back, the answer, the URLs it cited, latency and tokens.

The two can differ even for the same question, because the agent rewrites the question into its own search query.

### 4.3 The questions

Five questions, each testing one behaviour:

| ID | Question | What it tests |
|------|------------------------------------------|------------------------------------------|
| q01 | Do I need to book huts on the Milford Track? | Factual answer with a citation; the answer appears on two pages |
| q02 | How can I be a good manuhiri on the Lake Waikaremoana Great Walk? | Factual answer from one specific page |
| q03 | Where can I park? | Ambiguity: no track named, so the agent should ask which one |
| q04 | Hi! What can you help me with? | Greeting: answer directly, no search |
| q05 | What will an adult pay per night for a Routeburn Track hut in the 2031/32 season? | Unanswerable: the pages only cover 2026/27, so the agent must not guess |

### 4.4 Measures

| Measure | Plain meaning |
|-------------------------|-----------------------------------------------------------------|
| Expected page rank | Where the right page appears in the top five (1 is best). A question can list several acceptable pages. |
| MRR@5 | The average of 1/rank over questions with an expected page: 1.0 means the right page always came first. |
| Distinct pages / distinct texts | Of the five chunks returned, how many come from different pages, and how many have different text. Five of five means no space was wasted on repeats. |
| Chunks with page URL | Of the five chunks returned, how many carry the address of the page they come from. Without it, the agent can't cite the page. |
| Characters read | How much page text the agent's searches returned. Chunks of different sizes make "five chunks" mean different amounts of text. |
| Repeated text | The share of that text that a higher-ranked chunk had already shown, compared line by line. Unlike distinct texts, it also counts near-copies and overlap between chunks. |
| Invented addresses | URLs in the answer that were neither in the text the agent read nor the address of a page it retrieved. |
| Outcome | What the agent did: answered, declined (used the fixed "couldn't find" phrase), clarified (asked a question without searching) or error. |
| Cited expected URL | The answer text contains the right page's URL. |

Two design choices matter here. Pages are matched by URL, never by title, because titles in the index are file names and many pages share one (every track has a `fees-and-bookings.md`). And *distinct texts* compares chunk text with the header and leading headings removed, because a page and its copy have different URLs but identical text: counting pages alone would miss the duplication.

## 5. Baseline results

*In short: search finds the right page, and the agent behaves correctly on all five questions, but a large share of what it reads is repeated text.*

### 5.1 Retrieval only

<!-- table:retrieval:baseline -->
| id | expected rank | distinct pages | distinct texts | chunks with page URL |
|-----|--------------|--------------|--------------|--------------------|
| q01 | 1 | 3/5 | 4/5 | 2/5 |
| q02 | 1 | 4/5 | 5/5 | 3/5 |
| q03 | n/a | 3/5 | 5/5 | 0/5 |
| q04 | n/a | 5/5 | 3/5 | 0/5 |
| q05 | n/a | 3/5 | 3/5 | 1/5 |

MRR@5: 1.000 (2 questions with an expected page). Mean distinct pages: 3.60 of 5. Mean distinct texts: 4.00 of 5. Mean chunks with their page URL: 1.20 of 5.
Source: `eval/results/20261210T225537Z-baseline-retrieval.jsonl`.
<!-- /table -->

*Table 1. Retrieval only, baseline.*

### 5.2 End to end through the agent

<!-- table:agent:baseline -->
| id | outcome | searched | expected page retrieved (rank) | cited expected URL | distinct pages | distinct texts | characters read |
|-----|-----------|----------|--------------|------------|----------|----------|------------|
| q01 | answered | yes | 1 | yes | 3/5 | 3/5 | 9,797 |
| q02 | answered | yes | 1 | yes | 3/5 | 5/5 | 9,937 |
| q03 | clarified | no | n/a | n/a | n/a | n/a | n/a |
| q04 | answered | no | n/a | n/a | n/a | n/a | n/a |
| q05 | declined | yes | n/a | n/a | 3/5 | 3/5 | 9,736 |

Agent site-rag-agent version 2 (gpt-5.4-mini). Median latency: 3.3 s.
Source: `eval/results/20261210T225510Z-baseline.jsonl`.
<!-- /table -->

*Table 2. End to end, baseline.*

All five behaviours are what the instructions ask for: two cited answers, one clarifying question, one direct reply and one honest decline. For q05 the agent said it couldn't find the 2031/32 price, then gave the 2026/27 price clearly labelled as a different season.

## 6. Limitations found at baseline

*In short: most problems come from how the website was copied and stored, not from the model.*

### 6.1 Repeated content crowds the top five

*Ingestion.* There are three kinds of repetition:

- **Copies of pages.** Three tracks (Milford, Routeburn and Heaphy) have an `other-pages/` URL whose content is the same as the main track page. In q01 and q05, two of the five chunks the agent read were exact copies of other chunks in the same list (3 distinct texts of 5).
- **Pages that repeat their sub-pages.** A main track page includes the content of its "fees and bookings", "know before you go" and similar sub-pages. The same facts are therefore indexed at least twice, cut at different points, so they aren't exact copies but still compete for the same slots. In q01, the main Milford page and the fees-and-bookings page received identical reranker scores.
- **Shared footer text.** Eight of the ten main track pages, and two of the copies, end with the same "Nature needs your help" safety and conservation text. For the greeting q04, retrieval returned five different pages but only three different texts: the footer from four tracks.

For an assistant that reads only five chunks, every repeat is a passage it doesn't see. The *distinct texts* measure counts only exact repeats, so it understates the problem. Splitting the same pages at their headings instead (section 7.2) shows the real extent: before any repeats were removed, two chunks in five only repeated lines that one of the track's sub-pages also has.

### 6.2 The stored copy was missing headings and alerts

*Ingestion (crawling and conversion to Markdown). Found while preparing version 0.2.*

**Headings.** DOC's main track pages put most of their content in expandable panels. Once the browser has rendered such a page, the library that extracts the text can't identify the main content and falls back to a simpler mode that drops every heading, without a warning. The Tongariro page has more than 40 section headings on the website; its stored copy had only the page title.

The text was all there, but its meaning wasn't. A walking time that the website shows under "Mangatepopo Hut to Emerald Lakes" was stored as "**Time:** 3 hr 30 min" with nothing to say which section of the track it describes.

**Alerts.** Track alerts (closures, washouts, hut repairs) are loaded a moment after the page opens. The crawler waited up to five seconds and then stored whatever was there. When it was busy, the alerts hadn't arrived, and nothing reported it. The baseline copy of the Milford Track page has no alerts, although several had been published months earlier. For people planning a walk, this is the most serious gap found.

None of the five questions exposed either problem; reading the stored files and comparing two crawls did.

### 6.3 Citations depend on which chunk is retrieved

*Ingestion (index schema).* The index has no URL field. A page's URL and real title exist only in the header at the start of its first chunk. The agent can cite a URL only when that first chunk is among the five it reads. Later chunks carry no address at all; the title field holds only the file name.

The agent's built-in citation annotations don't help either: because there's no URL field, they point at the search service's address, not at the page. In the baseline the agent wrote correct URLs into its answers because the first chunks happened to be retrieved.

### 6.4 The agent's query rewriting makes retrieval vary between runs

*Retrieval and model.* The agent doesn't search with the user's words; it writes its own query, slightly different each time. Across three runs of the same agent version, the expected page for q02 came back at rank 1, then 2, then 1. The retrieval-only evaluation, which uses the question text, is therefore the stable measure for comparing ingestion changes; the agent's ranks are supporting evidence.

### 6.5 Instructions decide behaviour more than the model

*Model and prompt.* The first version of the agent's instructions said when to search but didn't insist. In that run the agent answered q01 without searching and listed sources it hadn't retrieved; it answered q03 for one track (Tongariro) instead of asking which; and for q05 it explained the gap without a clear "not found". Rewriting the instructions as an explicit choice on every turn (search, answer directly, or ask one clarifying question) and requiring a fixed sentence when results don't fully answer fixed all three. This is a prompt finding, not an ingestion one, but without it the ingestion experiments couldn't be measured.

### 6.6 Measuring needs care

*Evaluation.* Two early measurement choices were wrong and are corrected in the method above:

- Matching pages by title counted the wrong page whenever titles clashed. Matching by URL, rebuilt from the chunk's internal parent ID, fixed it.
- A single expected page per question penalised retrieval when the answer was also on another page. q01 scored rank 4 with one expected page, although the three chunks above it also answered the question; allowing both pages gives rank 1.

### 6.7 Platform and operations

*Not ingestion, but they shaped the lab.*

- **Model availability by region.** Claude models couldn't be deployed in Australia East and aren't listed as Foundry agent models, so the agent uses `gpt-5.4-mini`.
- **Soft delete.** Deleting a Foundry account keeps it soft-deleted for 48 hours, blocking its name. Teardown therefore purges it explicitly.
- **Role propagation.** New role assignments take minutes to apply; the indexing script retries on permission errors.
- **Hourly billing.** The search service is the only resource that bills while idle, so it's created and deleted each session from code.

## 7. Improving ingestion

*In short: four changes, made together, each answering a limitation from section 6. The stored text is cleaner and smaller, and search results repeat themselves far less. Answers held up on four questions; on the fifth the agent slipped once, and one recorded baseline run is too few to say whether that is new.*

### 7.1 What changes

| # | Change | Limitation targeted | Status |
|-----|------------------------------------------|----------------------|---------------------|
| E1 | Index each text once: skip the `other-pages/` copies, and drop a section from a main track page when one of its sub-pages has all the same lines | 6.1 copies, repeated sub-pages | Done (v0.2) |
| E2 | Remove the shared footer sections and page controls ("Book online", "Press and hold on map to activate") | 6.1 footer | Done (v0.2) |
| E3 | Store the page's URL, title, description and date, and the section's heading, as fields on every chunk, and put the URL in the chunk's text | 6.3 citations | Done (v0.2) |
| E4 | Keep the pages' headings, wait for their alerts, and split chunks at them instead of at a fixed size | 6.2 headings and alerts, 6.1 repeated sub-pages | Done (v0.2) |
| E5 | Foundry IQ knowledge base (agentic retrieval) instead of a single query | 6.4 query variation | Considered, as a separate version: it changes retrieval, not ingestion |

**How the chunks are made.** The crawler now does the splitting, because it's the step that sees a page's structure. A chunk never crosses a main section. Small neighbouring sections are joined up to 2,000 characters, the same limit as the baseline; longer ones are cut between paragraphs or table rows. There is no overlap. Every chunk starts with the headings it sits under, so a walking time always says which section of which track it belongs to. The search service only adds the vectors. Figure 2 shows the new flow.

![Architecture in version 0.2: the crawler stores Markdown and page chunks in two containers, and the indexer reads only the chunks](../architecture/site-search-architecture.drawio.png)

*Figure 2. The flows in version 0.2. Only ingestion (blue) differs from Figure 1: the crawler splits the pages and stores the chunks in a second container (I2), and the indexer fetches those chunks (I3) and embeds them (I4) without splitting anything itself.*

**A filter that would have removed too much.** The plan was to skip everything under `other-pages/`. Checking first showed that five Heaphy Track pages below that address, including tide tables and history, are real pages, not copies. Only the three copies are skipped.

### 7.2 Effect on the stored content

Measured on the crawl of 16 December 2026 that was indexed:

| | Baseline | Version 0.2 |
|---|---|---|
| Pages | 85 | 82 |
| Chunks | 363 | 228 |
| Chunks carrying their page URL | Only the first of each page | All |
| Track alerts stored | Incomplete | All 24 published that day |

*Table 3. Stored content, before and after.*

Without the second half of E1 there would have been 375 chunks: 147 of them, two in five, only repeated lines that a sub-page also has. A few repeats are left on purpose. They are sections, such as packing lists, that are the same for different tracks, and each copy says which track it is for.

### 7.3 Results

**The first attempt failed, in a useful way.** It stored the URL as a field of its own, which is the tidy way to do it, and changed one sentence of the agent's instructions to match. Retrieval looked better on most measures: no exact repeats, and an address stored with every chunk, though the expected page for q02 slipped from first to second. The answers were clearly worse: the agent wrote addresses that don't exist, answered the parking question for two tracks instead of asking which one, and gave a price for 2031/32. The cause of the invented addresses was that the agent's search tool passes only a chunk's text and title to the model. The URL field never reached it, and it filled the gap.

The second attempt put the URL in the first line of each chunk and restored the original instructions. It also made the search for repeats stricter, because the new *repeated text* measure showed that near-copies were still getting through where *distinct texts* showed a perfect score.

**Retrieval.** The expected page still comes first for both questions that have one. No chunk in any result is an exact copy of another (some lines still repeat), and all of them carry their address.

<!-- table:retrieval:exp-01-ingestion-cleanup-r2 -->
| id | expected rank | distinct pages | distinct texts | chunks with page URL |
|-----|--------------|--------------|--------------|--------------------|
| q01 | 1 | 3/5 | 5/5 | 5/5 |
| q02 | 1 | 4/5 | 5/5 | 5/5 |
| q03 | n/a | 5/5 | 5/5 | 5/5 |
| q04 | n/a | 4/5 | 5/5 | 5/5 |
| q05 | n/a | 4/5 | 5/5 | 5/5 |

MRR@5: 1.000 (2 questions with an expected page). Mean distinct pages: 4.00 of 5. Mean distinct texts: 5.00 of 5. Mean chunks with their page URL: 5.00 of 5.
Source: `eval/results/20261216T005343Z-exp-01-ingestion-cleanup-r2-retrieval.jsonl`.
<!-- /table -->

*Table 4. Retrieval only, version 0.2 (second attempt). Compare with Table 1.*

**Answers.** The agent's answers differ from run to run, so the second attempt was run five times. The baseline and the first attempt were each recorded once.

<!-- table:runs:baseline=Baseline,exp-01-ingestion-cleanup=First attempt,exp-01-ingestion-cleanup-r2=Second attempt -->
| version | runs | id | outcomes | cited expected URL | invented addresses | repeated text |
|----------------|------|-----|------------------------------|------------|------------|----------|
| Baseline | 1 | q01 | answered 1 | 1/1 | 0 | 52% |
| Baseline | 1 | q02 | answered 1 | 1/1 | 0 | 28% |
| Baseline | 1 | q03 | clarified 1 | n/a | 0 | n/a |
| Baseline | 1 | q04 | answered 1 | n/a | 0 | n/a |
| Baseline | 1 | q05 | declined 1 | n/a | 0 | 61% |
| First attempt | 1 | q01 | answered 1 | 1/1 | 1 | 42% |
| First attempt | 1 | q02 | answered 1 | 0/1 | 0 | 22% |
| First attempt | 1 | q03 | answered 1 | n/a | 1 | 23% |
| First attempt | 1 | q04 | answered 1 | n/a | 0 | n/a |
| First attempt | 1 | q05 | answered 1 | n/a | 2 | 41% |
| Second attempt | 5 | q01 | answered 5 | 5/5 | 0 | 23% |
| Second attempt | 5 | q02 | answered 5 | 5/5 | 0 | 1% |
| Second attempt | 5 | q03 | clarified 5 | n/a | 0 | n/a |
| Second attempt | 5 | q04 | answered 5 | n/a | 0 | n/a |
| Second attempt | 5 | q05 | declined 3, answered 1, error 1 | n/a | 0 | 9% |

Source: every agent run in `eval/results/` labelled `baseline`, `exp-01-ingestion-cleanup`, `exp-01-ingestion-cleanup-r2`.
<!-- /table -->

*Table 5. Every recorded agent run: the baseline, the first attempt and the second attempt. The error was a lost connection, not an answer.*

What the results support:

- **Less wasted reading.** Repeated text fell sharply on all three questions where both versions searched. The agent gets more different information from the same five chunks.
- **Reliable citations.** In the second attempt every cited address was real, and the expected page was cited every time.
- **No measurable gain in right answers.** The baseline already answered the two factual questions correctly, so these five questions can't show an improvement there.

What remains open:

- **The unanswerable question (q05) is not solved.** The agent declined in three of four completed runs. In the other it opened with a 2026/27 price as if it applied to 2031/32, and only then said that season isn't on the page. The baseline declined in its single recorded run, which isn't enough to say whether the new ingestion made this better or worse.
- **One recorded baseline run is too few.** Repeating the baseline on its saved copy of the website would settle this.

## 8. Discussion

*Early points, to be developed.*

- **What is indexed mattered more than how it is searched.** A small, clean site still produced heavy repetition, and lost its headings and alerts on the way into the index.
- **Read what is stored.** The two most serious problems, missing headings and missing alerts, didn't show in any score. They came to light by reading the stored files and comparing two crawls.
- **Measure search and answers separately, and both.** The first attempt improved most search measures and made the answers worse. The search evaluation alone would have misled.
- **A perfect score can mean a blunt measure.** *Distinct texts* reached five of five while two of the five chunks said nearly the same thing.

## 9. Conclusion

*To come.*

---

## Appendix A. Reproducing the results

From the repository root, signed in with `az login`:

```powershell
git checkout paper-v0.1        # the baseline
.\foundry\scripts\deploy.ps1 -Apply
.\search\scripts\up.ps1
.\agent\scripts\deploy-agent.ps1
.\eval\run-retrieval.ps1 -Label baseline
.\eval\run-eval.ps1 -Label baseline
.\search\scripts\down.ps1
```

Version 0.2 reads a different storage container (`website-chunks`), filled by its own crawl, so run the crawler (`site-crawler/`) before `up.ps1`. The baseline indexes the Markdown in `website-content`; a new crawl overwrites it, so the baseline copy is kept in `website-content-v0-1`. To rebuild the baseline, first copy those files back over `website-content`. Each evaluation run writes a `.jsonl` file with every question's full record and a summary in `eval/results/`. Agent answers vary slightly between runs.

## Appendix B. Glossary

| Term | Meaning |
|----------------------------|--------------------------------------------------------------|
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

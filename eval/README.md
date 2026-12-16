# eval

Repeatable evaluation runs for the paper. Two scripts, both reading `questions.jsonl` and writing to `results/`:

| Script | What it measures |
|---|---|
| `run-eval.ps1 -Label <label>` | End to end through the agent: answer, outcome (answered / declined / clarified / error), whether it searched, the search queries the agent wrote, the chunks its tool returned (page URLs and rank of the expected page), cited URLs, raw tool items, latency, token usage |
| `run-retrieval.ps1 -Label <label>` | Retrieval only, straight against the index with the agent's query shape (hybrid + semantic, k 50, top 5): titles, chunk and parent IDs, page URLs, search and reranker scores, rank of the expected page |

Running both on the same questions separates retrieval quality from the model's behaviour.

## Questions

`questions.jsonl` has one JSON object per line:

```json
{"id": "q01", "question": "...", "expected_url": "https://www.doc.govt.nz/... (optional)", "notes": "expected behaviour"}
{"id": "q02", "question": "...", "expected_url": ["https://www.doc.govt.nz/.../fees-and-bookings/", "https://www.doc.govt.nz/.../"], "notes": "..."}
```

The five entries are examples: a factual question, one with a known expected page, an ambiguous one, a greeting, and one that can't be answered. Replace or extend them with your 20–30. `expected_url` is one URL or a list of acceptable ones; a match on any of them counts. List more than one when the same answer is on several pages (a track's main page repeats much of its subpages, as q01 does). Leave it empty when no page is the answer.

## Run

```powershell
.\eval\run-retrieval.ps1 -Label baseline
.\eval\run-eval.ps1 -Label baseline                  # latest agent version
.\eval\run-eval.ps1 -Label baseline -AgentVersion 3  # a specific version
```

Search must be up. `run-eval` also needs the agent deployed. Each run writes `results/<UTC timestamp>-<label>.jsonl` (or `-retrieval.jsonl`) plus a `-summary.md`. Every record carries the run metadata (agent version, model, k, top), so results can be compared across runs.

## How outcomes are scored

- **declined:** the answer contains one of the fixed phrases from `agent/instructions.md` ("I couldn't find that in the DOC pages I can search." or "I can only help with questions about New Zealand's Great Walks."). If you change them there, change `NOT_FOUND`/`OUT_OF_SCOPE` in `run_eval.py`.
- **clarified:** no search, and the reply ends with a question mark.
- **answered:** anything else.
- **expected page retrieved (rank):** the expected URL is among the chunks the agent's own search returned. Page URLs are rebuilt from the chunk IDs in the tool output. Compare this with `run-retrieval`'s rank: the agent writes its own query (see `search_queries`), so the two can differ.
- **cited expected URL:** the expected URL is written in the answer text. The tool's `url_citation` annotations don't help: at baseline they carried the search endpoint, not the page, because that index had no URL field.
- **expected rank** (retrieval): the first top-N hit whose page URL matches any expected URL. The page URL is rebuilt from the chunk's `parent_id`, which encodes the blob path the crawler derived from the URL. A front-matter `url:` in the chunk also counts. Titles aren't used, because many pages share one (every Great Walk has a `fees-and-bookings.md`). MRR@N is averaged over questions that have an expected URL.
- **distinct pages / distinct texts** (both scripts): among the chunks returned, the number of different page URLs and the number of different chunk texts. Texts are compared with the front matter and leading headings removed and whitespace and case ignored, so a track page's chunk and its identical `other-pages/` copy count once, even though their URLs differ. Hits minus distinct texts is the number of top-N slots holding repeated text. Only exact repeats count; the same paragraphs split at different chunk boundaries don't. In `run-eval` the counts cover every chunk the agent's searches returned for the question.

- **repeated text:** the share of the returned text that a higher-ranked chunk had already shown, line by line. It also catches near-copies and overlap, which *distinct texts* misses.

The agent's answers differ between runs, so run `run-eval` several times with the same label; the paper's `runs` table sums them up.

The agent outcomes are heuristics. Read the answers in the `.jsonl` before drawing conclusions. In the baseline index, the agent could only cite a URL when it retrieved a page's first chunk, which carried the front matter (see `agent/README.md`). `run-retrieval` reports how many returned chunks carry their page URL.

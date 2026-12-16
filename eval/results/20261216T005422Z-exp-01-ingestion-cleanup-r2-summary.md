# Agent evaluation: exp-01-ingestion-cleanup-r2

- Run: 20261216T005422Z
- Agent: site-rag-agent version 4 (model gpt-5.4-mini)
- Questions: 5
- Answered: 3 · Declined: 1 · Clarified: 1 · Errors: 0
- Searched: 3 of 5
- Agent's search returned the expected page: 2 of 2 questions that have one
- Cited the expected URL: 2 of 2 questions that have one
- Chunks the agent's search returned, mean per question that searched: 5.00; distinct pages 3.67; distinct texts 5.00
- Median latency: 4.4 s

| id | outcome | searched | expected page retrieved (rank) | cited expected URL | distinct pages | distinct texts | latency (s) | question |
|---|---|---|---|---|---|---|---|---|
| q01 | answered | yes | 1 | yes | 3/5 | 5/5 | 7.273 | Do I need to book huts on the Milford Track? |
| q02 | answered | yes | 1 | yes | 5/5 | 5/5 | 5.133 | How can I be a good manuhiri on the Lake Waikaremoana Great Walk? |
| q03 | clarified | no | n/a | n/a | n/a | n/a | 1.939 | Where can I park? |
| q04 | answered | no | n/a | n/a | n/a | n/a | 1.772 | Hi! What can you help me with? |
| q05 | declined | yes | n/a | n/a | 3/5 | 5/5 | 4.427 | What will an adult pay per night for a Routeburn Track hut in the 2031/32 season? |

Outcomes are heuristic: *declined* means the reply contains one of the fixed phrases from agent/instructions.md; *clarified* means no search and the reply ends with a question mark. A question may list several acceptable expected URLs; any of them counts. *Cited* only counts URLs written in the answer: the tool's url_citation annotations carry the search endpoint, not the page, when the index has no URL field (as at baseline). *Distinct pages/texts* are counted over every chunk the agent's searches returned for the question (see run-retrieval's summary for definitions). Read the answers in the .jsonl file before drawing conclusions.

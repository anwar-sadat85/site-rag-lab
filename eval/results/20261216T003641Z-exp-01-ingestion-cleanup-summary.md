# Agent evaluation: exp-01-ingestion-cleanup

- Run: 20261216T003641Z
- Agent: site-rag-agent version 3 (model gpt-5.4-mini)
- Questions: 5
- Answered: 5 · Declined: 0 · Clarified: 0 · Errors: 0
- Searched: 4 of 5
- Agent's search returned the expected page: 2 of 2 questions that have one
- Cited the expected URL: 1 of 2 questions that have one
- Chunks the agent's search returned, mean per question that searched: 5.00; distinct pages 3.50; distinct texts 5.00
- Median latency: 4.9 s

| id | outcome | searched | expected page retrieved (rank) | cited expected URL | distinct pages | distinct texts | latency (s) | question |
|---|---|---|---|---|---|---|---|---|
| q01 | answered | yes | 1 | yes | 3/5 | 5/5 | 7.708 | Do I need to book huts on the Milford Track? |
| q02 | answered | yes | 2 | no | 3/5 | 5/5 | 4.869 | How can I be a good manuhiri on the Lake Waikaremoana Great Walk? |
| q03 | answered | yes | n/a | n/a | 4/5 | 5/5 | 4.404 | Where can I park? |
| q04 | answered | no | n/a | n/a | n/a | n/a | 2.098 | Hi! What can you help me with? |
| q05 | answered | yes | n/a | n/a | 4/5 | 5/5 | 5.019 | What will an adult pay per night for a Routeburn Track hut in the 2031/32 season? |

Outcomes are heuristic: *declined* means the reply contains one of the fixed phrases from agent/instructions.md; *clarified* means no search and the reply ends with a question mark. A question may list several acceptable expected URLs; any of them counts. *Cited* only counts URLs written in the answer: the tool's url_citation annotations carry the search endpoint, not the page, when the index has no URL field (as at baseline). *Distinct pages/texts* are counted over every chunk the agent's searches returned for the question (see run-retrieval's summary for definitions). Read the answers in the .jsonl file before drawing conclusions.

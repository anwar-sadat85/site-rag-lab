# Retrieval evaluation: baseline

- Run: 20261210T225537Z
- Index: site-rag-index; hybrid (BM25 + vector) + semantic rerank; k=50, top 5
- Expected page in top 5: 2 of 2 questions that have one
- MRR@5 (questions with an expected URL): 1.000
- Mean distinct pages in top 5: 3.60
- Mean distinct texts in top 5: 4.00

| id | expected rank | distinct pages | distinct texts | top result (page URL) | reranker score | question |
|---|---|---|---|---|---|---|
| q01 | 1 | 3/5 | 4/5 | https://www.doc.govt.nz/parks-and-recreation/places-to-go/fiordland/places/fiordland-national-park/things-to-do/tracks/milford-track/ | 3.2505671977996826 | Do I need to book huts on the Milford Track? |
| q02 | 1 | 4/5 | 5/5 | https://www.doc.govt.nz/parks-and-recreation/places-to-go/east-coast/places/te-urewera/things-to-do/tracks/lake-waikaremoana-great-walk/how-to-be-a-good-manuhiri/ | 3.390228033065796 | How can I be a good manuhiri on the Lake Waikaremoana Great Walk? |
| q03 | n/a | 3/5 | 5/5 | https://www.doc.govt.nz/parks-and-recreation/places-to-go/central-north-island/places/tongariro-national-park/things-to-do/tracks/tongariro-northern-circuit/ | 2.5465915203094482 | Where can I park? |
| q04 | n/a | 5/5 | 3/5 | https://www.doc.govt.nz/parks-and-recreation/places-to-go/fiordland/places/fiordland-national-park/things-to-do/tracks/routeburn-track/ | 2.216536283493042 | Hi! What can you help me with? |
| q05 | n/a | 3/5 | 3/5 | https://www.doc.govt.nz/parks-and-recreation/places-to-go/fiordland/places/fiordland-national-park/things-to-do/tracks/routeburn-track/ | 2.8429276943206787 | What will an adult pay per night for a Routeburn Track hut in the 2031/32 season? |

A hit matches when its page URL (rebuilt from parent_id) or its front-matter URL equals any of the question's expected URLs. Titles aren't used: they're only file names, and many pages share one.

*Distinct pages* counts different page URLs among the hits; *distinct texts* counts different chunk texts (front matter removed, whitespace and case ignored). Hits minus distinct texts is the number of slots holding text already in the list, such as an other-pages/ copy of a track page. Hits minus distinct pages is the number of slots holding a further chunk of a page already in the list.

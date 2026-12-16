"""Run every question in questions.jsonl straight against the search index, without the LLM.

Same query shape as the agent's tool: hybrid (BM25 + vector via the index's vectorizer,
k nearest neighbours) with semantic reranking, top N. Records title, chunk/parent ids, the
page URL (rebuilt from parent_id, which encodes the blob path), the URL stored with the chunk (url
field, or front matter in older indexes), chunk length, and search and reranker scores.
This isolates retrieval quality from the model. Writes <out-dir>/<timestamp>-<label>-retrieval.jsonl
and a matching -summary.md. Auth: your `az login`; you need Search Index Data Reader (up.ps1 grants it).
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from azure.identity import AzureCliCredential
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizableTextQuery

FRONT_MATTER_URL = re.compile(r'^url:\s*"?([^"\r\n]+)"?\s*$', re.MULTILINE)


URL_LINE = re.compile(r"\A\s*url: \S+\s*\n")
LEADING_HEADINGS = re.compile(r"\A\s*(?:#{1,6} .*(?:\n|\Z))+")
FRONT_MATTER_BLOCK = re.compile(r"\A---\s*\n.*?\n---\s*\n", re.DOTALL)


def norm_url(url: str) -> str:
    return url.strip().rstrip("/").lower()


def expected_urls(q: dict) -> list[str]:
    """expected_url may be one URL or a list of acceptable URLs; a hit on any of them counts."""
    value = q.get("expected_url") or []
    if isinstance(value, str):
        value = [value]
    return [u for u in value if u and u.strip()]


def text_key(text: str) -> str:
    """Identity of a chunk's text, for counting duplicates: front matter and the headings at
    the start removed, whitespace collapsed, lower-cased. The headings go because the same section
    sits under different ones on a track page and on its own page. Two chunks with the same key say
    the same thing (e.g. a track page and its other-pages/ copy), even though their URLs differ."""
    body = FRONT_MATTER_BLOCK.sub("", text or "", count=1)
    body = LEADING_HEADINGS.sub("", URL_LINE.sub("", body, count=1), count=1)
    return hashlib.sha1(" ".join(body.split()).lower().encode("utf-8")).hexdigest()[:12]


def repeated_share(texts: list[str]) -> float:
    """Share of the page text (0 to 1) that a higher-ranked chunk in the list already contained,
    compared line by line. Unlike distinct texts, this also sees near-copies and chunk overlap."""
    seen, total, repeated = set(), 0, 0
    for text in texts:
        body = URL_LINE.sub("", FRONT_MATTER_BLOCK.sub("", text or "", count=1), count=1)
        lines = {" ".join(l.split()).lower() for l in body.splitlines() if l.strip() and not l.startswith("#")}
        total += sum(map(len, lines))
        repeated += sum(len(l) for l in lines & seen)
        seen |= lines
    return repeated / total if total else 0.0


def distinct_counts(items: list) -> tuple[int, int]:
    """(distinct pages, distinct texts) among hits that carry page_url and text_key."""
    pages = {h.get("page_url") or h.get("chunk_id") for h in items}
    texts = {h.get("text_key") for h in items}
    return len(pages), len(texts)


def mean(values: list) -> float:
    return sum(values) / len(values) if values else 0.0


def page_url_from_parent(parent_id: str, container: str = "website-content") -> str | None:
    """Rebuild a chunk's page URL from its parent_id.

    parent_id is the indexer's document key: the blob URL in URL-safe base64, with the
    number of '=' padding characters appended as a digit. The crawler names each blob
    <host>/<url path>.md, so the page URL is https://<host>/<url path>/. Titles can't be
    used for this: they are only the file name, and many pages share one (fees-and-bookings.md).
    Pages whose URL had a query string get a hash suffix and won't round-trip exactly.
    """
    if not parent_id or not parent_id[-1].isdigit():
        return None
    try:
        blob_url = base64.urlsafe_b64decode(parent_id[:-1] + "=" * int(parent_id[-1])).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return None
    marker = f"/{container}/"
    if marker not in blob_url:
        return None
    path = blob_url.split(marker, 1)[1]
    if path.endswith(".md"):
        path = path[:-3]
    host, _, rest = path.partition("/")
    return f"https://{host}/" + (f"{rest}/" if rest and rest != "index" else "")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", required=True)
    parser.add_argument("--index", required=True)
    parser.add_argument("--semantic-config", required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--questions", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--k", type=int, default=50, help="Vector nearest neighbours.")
    parser.add_argument("--top", type=int, default=5, help="Results kept after semantic reranking.")
    args = parser.parse_args()

    questions = [json.loads(l) for l in args.questions.read_text(encoding="utf-8").splitlines() if l.strip()]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    safe_label = re.sub(r"[^A-Za-z0-9_.-]", "-", args.label)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir / f"{stamp}-{safe_label}-retrieval.jsonl"
    meta = {"label": args.label, "timestamp": stamp, "index": args.index, "k": args.k, "top": args.top,
            "query": "hybrid (BM25 + vector) + semantic rerank"}

    client = SearchClient(args.endpoint, args.index, AzureCliCredential())
    records = []
    with out.open("w", encoding="utf-8") as f:
        for q in questions:
            started = time.perf_counter()
            results = client.search(
                search_text=q["question"],
                vector_queries=[VectorizableTextQuery(text=q["question"], k_nearest_neighbors=args.k, fields="text_vector")],
                query_type="semantic",
                semantic_configuration_name=args.semantic_config,
                top=args.top,
                select=["chunk_id", "parent_id", "title", "heading", "url", "chunk"],
            )
            hits, chunk_texts = [], []
            for rank, doc in enumerate(results, start=1):
                chunk = doc.get("chunk") or ""
                chunk_texts.append(chunk)
                m = FRONT_MATTER_URL.search(chunk)
                hits.append({
                    "rank": rank,
                    "title": doc.get("title"),
                    "page_url": page_url_from_parent(doc.get("parent_id") or ""),
                    "front_matter_url": m.group(1).strip() if m else None,
                    "url": doc.get("url"),
                    "heading": doc.get("heading"),
                    "chunk_chars": len(chunk),
                    "chunk_id": doc.get("chunk_id"),
                    "parent_id": doc.get("parent_id"),
                    "search_score": doc.get("@search.score"),
                    "reranker_score": doc.get("@search.reranker_score"),
                    "text_key": text_key(chunk),
                    "chunk_preview": chunk[:300],
                })
            latency = time.perf_counter() - started

            wanted = {norm_url(u) for u in expected_urls(q)}
            match_rank = None
            for h in hits:
                if any(u and norm_url(u) in wanted for u in (h["page_url"], h["front_matter_url"], h["url"])):
                    match_rank = h["rank"]
                    break
            pages, texts = distinct_counts(hits)
            record = {"id": q["id"], "question": q["question"], "expected_urls": expected_urls(q),
                      "expected_rank": match_rank, "distinct_pages": pages, "distinct_texts": texts, "repeated_share": round(repeated_share(chunk_texts), 3),
                      "hits": hits, "latency_s": round(latency, 3), "run": meta}
            records.append(record)
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            top = hits[0] if hits else {}
            print(f"  {q['id']}: expected@{match_rank or '-'}  pages {pages}/{len(hits)}  texts {texts}/{len(hits)}  "
                  f"top1={top.get('page_url') or top.get('title')} (rerank {top.get('reranker_score')})")

    with_expected = [r for r in records if r["expected_urls"]]
    found = [r for r in with_expected if r["expected_rank"]]
    mrr = sum(1 / r["expected_rank"] for r in found) / len(with_expected) if with_expected else 0
    with_hits = [r for r in records if r["hits"]]
    lines = [
        f"# Retrieval evaluation: {args.label}",
        "",
        f"- Run: {stamp}",
        f"- Index: {args.index}; {meta['query']}; k={args.k}, top {args.top}",
        f"- Expected page in top {args.top}: {len(found)} of {len(with_expected)} questions that have one",
        f"- MRR@{args.top} (questions with an expected URL): {mrr:.3f}",
        f"- Mean distinct pages in top {args.top}: {mean([r['distinct_pages'] for r in with_hits]):.2f}",
        f"- Mean distinct texts in top {args.top}: {mean([r['distinct_texts'] for r in with_hits]):.2f}",
        f"- Mean share of text repeated within the top {args.top}: "
        f"{mean([r['repeated_share'] for r in with_hits]):.0%}",
        f"- Mean chunks carrying their page URL in top {args.top}: "
        f"{mean([sum(bool(h['url'] or h['front_matter_url']) for h in r['hits']) for r in with_hits]):.2f}",
        f"- Mean characters returned in top {args.top}: "
        f"{mean([sum(h['chunk_chars'] for h in r['hits']) for r in with_hits]):.0f}",
        "",
        "| id | expected rank | distinct pages | distinct texts | top result (page URL) | reranker score | question |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in records:
        top = r["hits"][0] if r["hits"] else {}
        rank = "n/a" if not r["expected_urls"] else (r["expected_rank"] or "not in top")
        qtext = r["question"].replace("|", "\\|")
        n = len(r["hits"])
        lines.append(f"| {r['id']} | {rank} | {r['distinct_pages']}/{n} | {r['distinct_texts']}/{n} | "
                     f"{top.get('page_url') or top.get('title', '')} | {top.get('reranker_score', '')} | {qtext} |")
    lines += [
        "",
        "A hit matches when its page URL (rebuilt from parent_id) or its front-matter URL equals "
        "any of the question's expected URLs. Titles aren't used: they're only file names, and many pages share one.",
        "",
        "*Distinct pages* counts different page URLs among the hits; *distinct texts* counts different chunk "
        "texts (front matter and leading headings removed, whitespace and case ignored). Hits minus distinct texts is the number of "
        "slots holding text already in the list, such as an other-pages/ copy of a track page. Hits minus "
        "distinct pages is the number of slots holding a further chunk of a page already in the list.",
    ]
    summary = out.with_name(out.stem + "-summary.md")
    summary.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nResults: {out}\nSummary: {summary}")


if __name__ == "__main__":
    main()

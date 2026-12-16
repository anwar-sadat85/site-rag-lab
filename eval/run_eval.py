"""Send every question in questions.jsonl to the Foundry agent and record what it did.

For each question: the answer, URLs cited in the text, the search queries the agent wrote, the
chunks its Azure AI Search tool returned (with page URLs rebuilt from the chunk IDs), every
raw tool item, latency and token usage. Writes <out-dir>/<timestamp>-<label>.jsonl and a matching
-summary.md. Each question is sent as a fresh, single-turn request.
Auth: your `az login` (Entra ID); you need Foundry User on the Foundry account.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from azure.ai.projects import AIProjectClient
from azure.identity import AzureCliCredential

from run_retrieval import distinct_counts, expected_urls, mean, page_url_from_parent
from text_measures import text_key

# Must match the exact phrases in agent/instructions.md.
NOT_FOUND = "I couldn't find that in the DOC pages I can search."
OUT_OF_SCOPE = "I can only help with questions about New Zealand's Great Walks."

URL_RE = re.compile(r"https?://[^\s)\]>\"']+")


def norm_url(url: str) -> str:
    return url.strip().rstrip(".,;").rstrip("/").lower()


# Index chunk IDs look like <12 hex>_<parent_id>_pages_<n>; parent_id encodes the blob path.
CHUNK_ID_RE = re.compile(r"^[0-9a-f]+_(.+)_pages_\d+$")


def search_calls(tool_items: list) -> tuple[list, list]:
    """The queries the agent sent to its Azure AI Search tool, and the chunks it got back."""
    queries, retrieved = [], []
    for item in tool_items:
        if item.get("type") == "azure_ai_search_call":
            try:
                queries.append(json.loads(item.get("arguments") or "{}").get("query"))
            except json.JSONDecodeError:
                queries.append(item.get("arguments"))
        elif item.get("type") == "azure_ai_search_call_output":
            try:
                docs = json.loads(item.get("output") or "{}").get("documents", [])
            except json.JSONDecodeError:
                docs = []
            for rank, doc in enumerate(docs, start=1):
                m = CHUNK_ID_RE.match(doc.get("id") or "")
                content = (doc.get("content") or "").rstrip()
                title = doc.get("title") or ""
                if title and content.endswith(title):  # the tool appends the title as a last line
                    content = content[: -len(title)]
                retrieved.append({
                    "call": len(queries),
                    "rank": rank,
                    "title": title,
                    "page_url": page_url_from_parent(m.group(1)) if m else None,
                    "chunk_id": doc.get("id"),
                    "score": doc.get("score"),
                    "url": doc.get("url"),  # what the tool reports; not always the page
                    "chunk_chars": len(content),
                    "text_key": text_key(content),
                })
    return queries, retrieved


def plain(text: str) -> str:
    """Lower-case and straighten typographic quotes, so the model's ’ matches the phrase's '."""
    return text.translate(str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"'})).lower()


def classify(answer: str, searched: bool, error: str | None) -> str:
    if error:
        return "error"
    if plain(NOT_FOUND) in plain(answer) or plain(OUT_OF_SCOPE) in plain(answer):
        return "declined"
    if not searched and answer.rstrip().endswith("?"):
        return "clarified"
    return "answered"


def run_question(openai, agent_ref: dict, q: dict) -> dict:
    record = {"id": q["id"], "question": q["question"], "expected_urls": expected_urls(q),
              "notes": q.get("notes", "")}
    started = time.perf_counter()
    try:
        response = openai.responses.create(input=q["question"], extra_body={"agent_reference": agent_ref})
    except Exception as exc:  # recorded, so one failure doesn't stop the run
        record.update(latency_s=round(time.perf_counter() - started, 3), error=f"{type(exc).__name__}: {exc}",
                      answer="", searched=False, cited_urls=[], tool_items=[], search_queries=[], retrieved=[],
                      retrieved_distinct_pages=0, retrieved_distinct_texts=0)
        record["outcome"] = classify("", False, record["error"])
        record["cited_expected_url"] = False
        record["retrieved_expected_rank"] = None
        return record
    latency = time.perf_counter() - started

    texts, cited, tool_items = [], [], []
    for item in response.output or []:
        data = item.model_dump(exclude_none=True)
        if data.get("type") == "message":
            for part in data.get("content", []):
                if part.get("type") == "output_text":
                    texts.append(part.get("text", ""))
                    for ann in part.get("annotations", []):
                        if ann.get("type") == "url_citation":
                            cited.append({"url": ann.get("url", ""), "title": ann.get("title", "")})
        else:
            tool_items.append(data)

    answer = "\n".join(texts).strip()
    urls = [c["url"] for c in cited if c["url"]] + URL_RE.findall(answer)
    searched = any("search" in str(t.get("type", "")) for t in tool_items)
    wanted = {norm_url(u) for u in record["expected_urls"]}
    queries, retrieved = search_calls(tool_items)
    retrieved_rank = next((d["rank"] for d in retrieved
                           if d["page_url"] and norm_url(d["page_url"]) in wanted), None)
    pages, texts = distinct_counts(retrieved)

    record.update(
        answer=answer,
        outcome=classify(answer, searched, None),
        searched=searched,
        tool_item_types=[t.get("type") for t in tool_items],
        citations=cited,
        cited_urls=sorted(set(urls)),
        cited_expected_url=bool(wanted & {norm_url(u) for u in urls}),
        search_queries=queries,
        retrieved=retrieved,
        retrieved_expected_rank=retrieved_rank,
        retrieved_distinct_pages=pages,
        retrieved_distinct_texts=texts,
        tool_items=tool_items,
        latency_s=round(latency, 3),
        usage=response.usage.model_dump(exclude_none=True) if response.usage else None,
        response_id=response.id,
        error=None,
    )
    return record


def write_summary(path: Path, meta: dict, records: list) -> None:
    counts = {k: sum(r["outcome"] == k for r in records) for k in ("answered", "declined", "clarified", "error")}
    with_expected = [r for r in records if r["expected_urls"]]
    hits = sum(r["cited_expected_url"] for r in with_expected)
    retrieved_hits = sum(bool(r.get("retrieved_expected_rank")) for r in with_expected)
    with_docs = [r for r in records if r.get("retrieved")]
    latencies = sorted(r["latency_s"] for r in records if not r.get("error"))
    median = latencies[len(latencies) // 2] if latencies else 0

    lines = [
        f"# Agent evaluation: {meta['label']}",
        "",
        f"- Run: {meta['timestamp']}",
        f"- Agent: {meta['agent']} version {meta['agent_version']} (model {meta['model']})",
        f"- Questions: {len(records)}",
        f"- Answered: {counts['answered']} · Declined: {counts['declined']} · "
        f"Clarified: {counts['clarified']} · Errors: {counts['error']}",
        f"- Searched: {sum(r['searched'] for r in records)} of {len(records)}",
        f"- Agent's search returned the expected page: {retrieved_hits} of {len(with_expected)} questions that have one",
        f"- Cited the expected URL: {hits} of {len(with_expected)} questions that have one",
        f"- Chunks the agent's search returned, mean per question that searched: "
        f"{mean([len(r['retrieved']) for r in with_docs]):.2f}; distinct pages "
        f"{mean([r['retrieved_distinct_pages'] for r in with_docs]):.2f}; distinct texts "
        f"{mean([r['retrieved_distinct_texts'] for r in with_docs]):.2f}",
        f"- Median latency: {median:.1f} s",
        "",
        "| id | outcome | searched | expected page retrieved (rank) | cited expected URL | distinct pages | distinct texts | latency (s) | question |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in records:
        exp = "n/a" if not r["expected_urls"] else ("yes" if r["cited_expected_url"] else "no")
        ret = "n/a" if not r["expected_urls"] else (r.get("retrieved_expected_rank") or "no")
        n = len(r.get("retrieved") or [])
        pages = f"{r['retrieved_distinct_pages']}/{n}" if n else "n/a"
        texts = f"{r['retrieved_distinct_texts']}/{n}" if n else "n/a"
        q = r["question"].replace("|", "\\|")
        lines.append(f"| {r['id']} | {r['outcome']} | {'yes' if r['searched'] else 'no'} | {ret} | {exp} | "
                     f"{pages} | {texts} | {r['latency_s']} | {q} |")
    lines += [
        "",
        "Outcomes are heuristic: *declined* means the reply contains one of the fixed phrases from "
        "agent/instructions.md; *clarified* means no search and the reply ends with a question mark. "
        "A question may list several acceptable expected URLs; any of them counts. "
        "*Cited* only counts URLs written in the answer: the tool's url_citation annotations carry the "
        "search endpoint, not the page, when the index has no URL field (as at baseline). "
        "*Distinct pages/texts* are counted over every chunk the agent's searches returned for the question "
        "(see run-retrieval's summary for definitions). "
        "Read the answers in the .jsonl file before drawing conclusions.",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-endpoint", required=True)
    parser.add_argument("--agent-name", required=True)
    parser.add_argument("--agent-version", help="Default: the latest version.")
    parser.add_argument("--label", required=True)
    parser.add_argument("--questions", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args()

    questions = [json.loads(l) for l in args.questions.read_text(encoding="utf-8").splitlines() if l.strip()]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    safe_label = re.sub(r"[^A-Za-z0-9_.-]", "-", args.label)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir / f"{stamp}-{safe_label}.jsonl"

    with AIProjectClient(endpoint=args.project_endpoint, credential=AzureCliCredential()) as project:
        if args.agent_version:
            version = project.agents.get_version(args.agent_name, args.agent_version)
        else:
            version = next(iter(project.agents.list_versions(args.agent_name, limit=1, order="desc")))
        model = version.definition.get("model") if hasattr(version.definition, "get") else None
        agent_ref = {"type": "agent_reference", "name": args.agent_name, "version": version.version}
        meta = {"label": args.label, "timestamp": stamp, "agent": args.agent_name,
                "agent_version": version.version, "model": model}
        print(f"Agent {args.agent_name} version {version.version} ({model}); {len(questions)} questions.")

        records = []
        with project.get_openai_client() as openai, out.open("w", encoding="utf-8") as f:
            for q in questions:
                r = run_question(openai, agent_ref, q)
                r.update(run=meta)
                records.append(r)
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                print(f"  {r['id']}: {r['outcome']:9} searched={r['searched']!s:5} {r['latency_s']:6.1f}s"
                      + (f"  {r['error']}" if r.get("error") else ""))

    summary = out.with_name(out.stem + "-summary.md")
    write_summary(summary, meta, records)
    print(f"\nResults: {out}\nSummary: {summary}")


if __name__ == "__main__":
    main()

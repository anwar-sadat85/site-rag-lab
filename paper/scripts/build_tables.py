"""Fill the results tables in paper.md from eval/results, so no number is typed by hand.

paper.md marks each generated table with a pair of comments:

    <!-- table:retrieval:<label> -->  ...  <!-- /table -->
    <!-- table:agent:<label> -->      ...  <!-- /table -->

Everything between them is replaced with a table built from the newest run with that label
(eval/results/<timestamp>-<label>-retrieval.jsonl or <timestamp>-<label>.jsonl).
Run from anywhere: python paper/scripts/build_tables.py [--check]
--check exits 1 if paper.md would change, without writing it.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAPER = ROOT / "paper" / "paper.md"
RESULTS = ROOT / "eval" / "results"
BLOCK = re.compile(r"(<!-- table:(retrieval|agent):([A-Za-z0-9_.-]+) -->\n)(.*?)(<!-- /table -->)", re.DOTALL)


def latest(kind: str, label: str) -> Path:
    if kind == "retrieval":
        files = sorted(RESULTS.glob(f"*-{label}-retrieval.jsonl"))
    else:
        files = sorted(f for f in RESULTS.glob(f"*-{label}.jsonl") if not f.name.endswith("-retrieval.jsonl"))
    if not files:
        sys.exit(f"No {kind} results for label '{label}' in {RESULTS}")
    return files[-1]  # names start with a UTC timestamp, so the last is the newest


def load(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def mean(values: list) -> float:
    return sum(values) / len(values) if values else 0.0


def retrieval_table(records: list[dict], source: Path) -> str:
    def with_url(r):  # url field, or (older indexes) front matter inside the chunk
        return sum(bool(h.get("url") or h.get("front_matter_url")) for h in r["hits"])

    rows = ["| id | expected rank | distinct pages | distinct texts | chunks with page URL |", "|---|---|---|---|---|"]
    for r in records:
        n = len(r["hits"])
        rank = "n/a" if not r["expected_urls"] else (r["expected_rank"] or "not in top")
        rows.append(f"| {r['id']} | {rank} | {r['distinct_pages']}/{n} | {r['distinct_texts']}/{n} | {with_url(r)}/{n} |")
    with_expected = [r for r in records if r["expected_urls"]]
    mrr = mean([1 / r["expected_rank"] if r["expected_rank"] else 0 for r in with_expected])
    with_hits = [r for r in records if r["hits"]]
    top = records[0]["run"]["top"] if records else 5
    return "\n".join(rows) + (
        f"\n\nMRR@{top}: {mrr:.3f} ({len(with_expected)} questions with an expected page). "
        f"Mean distinct pages: {mean([r['distinct_pages'] for r in with_hits]):.2f} of {top}. "
        f"Mean distinct texts: {mean([r['distinct_texts'] for r in with_hits]):.2f} of {top}. "
        f"Mean chunks with their page URL: {mean([with_url(r) for r in with_hits]):.2f} of {top}.\n"
        f"Source: `{source.relative_to(ROOT).as_posix()}`.\n"
    )


def chars_read(r: dict) -> int:
    """Characters of page text the agent's searches returned, from the raw tool output."""
    total = 0
    for item in r.get("tool_items") or []:
        if item.get("type") == "azure_ai_search_call_output":
            docs = json.loads(item.get("output") or "{}").get("documents", [])
            total += sum(len(d.get("content") or "") for d in docs)
    return total


def agent_table(records: list[dict], source: Path) -> str:
    rows = ["| id | outcome | searched | expected page retrieved (rank) | cited expected URL | distinct pages | distinct texts | characters read |",
            "|---|---|---|---|---|---|---|---|"]
    for r in records:
        has_expected = bool(r["expected_urls"])
        n = len(r.get("retrieved") or [])
        rank = (r.get("retrieved_expected_rank") or "no") if has_expected else "n/a"
        cited = ("yes" if r["cited_expected_url"] else "no") if has_expected else "n/a"
        pages = f"{r['retrieved_distinct_pages']}/{n}" if n else "n/a"
        texts = f"{r['retrieved_distinct_texts']}/{n}" if n else "n/a"
        searched = "yes" if r["searched"] else "no"
        rows.append(f"| {r['id']} | {r['outcome']} | {searched} | {rank} | {cited} | {pages} | {texts} | {f'{chars_read(r):,}' if n else 'n/a'} |")
    latencies = sorted(r["latency_s"] for r in records if not r.get("error"))
    median = latencies[len(latencies) // 2] if latencies else 0
    run = records[0]["run"] if records else {}
    return "\n".join(rows) + (
        f"\n\nAgent {run.get('agent')} version {run.get('agent_version')} ({run.get('model')}). "
        f"Median latency: {median:.1f} s.\n"
        f"Source: `{source.relative_to(ROOT).as_posix()}`.\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="Exit 1 if paper.md is out of date; don't write.")
    args = parser.parse_args()

    text = PAPER.read_text(encoding="utf-8")

    def render(m: re.Match) -> str:
        kind, label = m.group(2), m.group(3)
        path = latest(kind, label)
        body = (retrieval_table if kind == "retrieval" else agent_table)(load(path), path)
        print(f"{kind}:{label} <- {path.name}")
        return m.group(1) + body + m.group(5)

    new = BLOCK.sub(render, text)
    if new == text:
        print("paper.md is up to date.")
        return
    if args.check:
        sys.exit("paper.md is out of date: run python paper/scripts/build_tables.py")
    PAPER.write_text(new, encoding="utf-8")
    print("paper.md updated.")


if __name__ == "__main__":
    main()

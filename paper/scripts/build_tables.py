"""Fill the results tables in paper.md from eval/results, so no number is typed by hand.

paper.md marks each generated table with a pair of comments:

    <!-- table:retrieval:<label> -->  ...  <!-- /table -->
    <!-- table:agent:<label> -->      ...  <!-- /table -->
    <!-- table:runs:<label>=<name>,<label>=<name> -->  ...  <!-- /table -->

Everything between them is replaced with a table built from the newest run with that label
(eval/results/<timestamp>-<label>-retrieval.jsonl or <timestamp>-<label>.jsonl). A runs table sums up
every agent run of each label, because the agent's answers differ between runs; =<name> is the name
to show. The dashes under each header set the column widths in the PDF (Pandoc uses their proportions).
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
URL = re.compile(r"https?://[^\s)\]>\"'\u3010\u3011]+")
sys.path.insert(0, str(ROOT / "eval"))

from text_measures import repeated_share  # noqa: E402

BLOCK = re.compile(r"(<!-- table:(retrieval|agent|runs):([A-Za-z0-9_.,= -]+?) -->\n)(.*?)(<!-- /table -->)", re.DOTALL)


def latest(kind: str, label: str) -> Path:
    if kind == "retrieval":
        files = sorted(RESULTS.glob(f"*Z-{label}-retrieval.jsonl"))
    else:
        files = sorted(f for f in RESULTS.glob(f"*Z-{label}.jsonl") if not f.name.endswith("-retrieval.jsonl"))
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

    rows = ["| id | expected rank | distinct pages | distinct texts | chunks with page URL |", "|-----|--------------|--------------|--------------|--------------------|"]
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


def texts_read(r: dict) -> list[str]:
    """The page texts the agent's searches returned, from the raw tool output."""
    texts = []
    for item in r.get("tool_items") or []:
        if item.get("type") == "azure_ai_search_call_output":
            docs = json.loads(item.get("output") or "{}").get("documents", [])
            texts += [d.get("content") or "" for d in docs]
    return texts


def invented_urls(r: dict) -> int:
    """Addresses in the answer that were neither in the text the agent read nor a page it retrieved."""
    norm = lambda u: u.rstrip(".,;").rstrip("/").lower()  # noqa: E731
    read = " ".join(texts_read(r)).lower()
    pages = {norm(d["page_url"]) for d in r.get("retrieved") or [] if d.get("page_url")}
    return len({u for u in map(norm, URL.findall(r["answer"])) if u not in read and u not in pages})


def runs_table(labels: list[str]) -> str:
    rows = ["| version | runs | id | outcomes | cited expected URL | invented addresses | repeated text |",
            "|----------------|------|-----|------------------------------|------------|------------|----------|"]
    for label in labels:
        label, _, name = label.partition("=")
        files = sorted(f for f in RESULTS.glob(f"*Z-{label}.jsonl"))
        if not files:
            sys.exit(f"No agent results for label '{label}' in {RESULTS}")
        runs = [load(f) for f in files]
        for group in zip(*runs):
            ok = [r for r in group if not r.get("error")]
            counts = {}
            for r in group:
                counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
            outcomes = ", ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda x: -x[1]))
            cited = f"{sum(r['cited_expected_url'] for r in ok)}/{len(ok)}" if group[0]["expected_urls"] else "n/a"
            shares = [repeated_share(texts_read(r)) for r in ok if r.get("retrieved")]
            rows.append(f"| {name or label} | {len(group)} | {group[0]['id']} | {outcomes} | {cited} | "
                        f"{sum(invented_urls(r) for r in ok)} | {f'{mean(shares):.0%}' if shares else 'n/a'} |")
    return "\n".join(rows) + "\n\nSource: every agent run in `eval/results/` labelled " + ", ".join(
        f"`{l.partition('=')[0]}`" for l in labels) + ".\n"


def agent_table(records: list[dict], source: Path) -> str:
    rows = ["| id | outcome | searched | expected page retrieved (rank) | cited expected URL | distinct pages | distinct texts | characters read |",
            "|-----|-----------|----------|--------------|------------|----------|----------|------------|"]
    for r in records:
        has_expected = bool(r["expected_urls"])
        n = len(r.get("retrieved") or [])
        rank = (r.get("retrieved_expected_rank") or "no") if has_expected else "n/a"
        cited = ("yes" if r["cited_expected_url"] else "no") if has_expected else "n/a"
        pages = f"{r['retrieved_distinct_pages']}/{n}" if n else "n/a"
        texts = f"{r['retrieved_distinct_texts']}/{n}" if n else "n/a"
        searched = "yes" if r["searched"] else "no"
        rows.append(f"| {r['id']} | {r['outcome']} | {searched} | {rank} | {cited} | {pages} | {texts} | {f'{sum(map(len, texts_read(r))):,}' if n else 'n/a'} |")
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
        if kind == "runs":
            print(f"runs:{label}")
            return m.group(1) + runs_table(label.split(",")) + m.group(5)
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

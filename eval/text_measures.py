"""Measures on chunk text, standard library only, shared by the evaluations and the paper's tables."""

from __future__ import annotations

import hashlib
import re

URL_LINE = re.compile(r"\A\s*url: \S+\s*\n")
LEADING_HEADINGS = re.compile(r"\A\s*(?:#{1,6} .*(?:\n|\Z))+")
FRONT_MATTER_BLOCK = re.compile(r"\A---\s*\n.*?\n---\s*\n", re.DOTALL)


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

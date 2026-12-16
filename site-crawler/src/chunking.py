"""Split a page's Markdown into chunks at its headings.

A chunk never crosses a level-2 heading. Small neighbouring sections under the same level-2
heading are joined up to max_chars; a section longer than that is cut between paragraphs, list
items or table rows (a cut table repeats its header). There is no overlap. Every chunk starts
with the headings it sits under, so "Time: 3 hr 30 min" still says which leg of which track.
"""
from __future__ import annotations

import base64
import hashlib
import re

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$")
MAX_CHARS = 2000


def parse_sections(body: str) -> list[tuple[list[tuple[int, str]], str]]:
    """[(heading path, text under that heading)], in page order. Headings with no text of their
    own are left out; they still appear in the paths of the sections below them."""
    path: list[tuple[int, str]] = []
    sections, lines = [], []

    def flush():
        text = "\n".join(lines).strip()
        if text:
            sections.append((list(path), text))
        lines.clear()

    for line in body.splitlines():
        m = HEADING.match(line)
        if not m:
            lines.append(line)
            continue
        flush()
        level = len(m.group(1))
        while path and path[-1][0] >= level:
            path.pop()
        path.append((level, m.group(2)))
    flush()
    return sections


def split_text(text: str, limit: int) -> list[str]:
    """Cut text into pieces of at most limit characters, at the largest natural break available."""
    if len(text) <= limit:
        return [text]
    blocks, sep = re.split(r"\n{2,}", text), "\n\n"
    header = ""
    if len(blocks) == 1:
        blocks, sep = text.split("\n"), "\n"
        if len(blocks) > 2 and blocks[0].startswith("|") and re.match(r"^\|[\s:|-]+\|\s*$", blocks[1]):
            header = "\n".join(blocks[:2]) + "\n"
            blocks = blocks[2:]
    if len(blocks) == 1:
        blocks, sep = re.split(r"(?<=[.!?])\s+", text), " "
    if len(blocks) == 1:  # no natural break left
        return [text[i:i + limit] for i in range(0, len(text), limit)]

    room = max(limit - len(header), 1)
    pieces, current = [], ""
    for block in blocks:
        for part in split_text(block, room):
            if current and len(current) + len(sep) + len(part) > room:
                pieces.append(header + current)
                current = part
            else:
                current = f"{current}{sep}{part}" if current else part
    if current:
        pieces.append(header + current)
    return pieces


def render(path: list[tuple[int, str]]) -> str:
    return "\n".join(f"{'#' * level} {text}" for level, text in path)


def chunk_markdown(title: str, body: str, max_chars: int = MAX_CHARS) -> list[dict]:
    """[{"heading": "Fees and bookings > Hut fees", "chunk": "# <page title>\\n## ..."}]"""
    root = [(1, title)]
    chunks: list[dict] = []
    current: dict | None = None

    for path, text in parse_sections(body):
        path = root + [h for h in path if h[0] > 1]
        group = path[:2] if len(path) > 1 and path[1][0] == 2 else root
        prefix = render(path)
        if current and current["group"] == group:
            # Only the headings that differ from the previous section need repeating.
            shared = 0
            for a, b in zip(current["path"], path):
                if a != b:
                    break
                shared += 1
            addition = "\n\n" + "\n".join(filter(None, [render(path[shared:]), text]))
            if len(current["chunk"]) + len(addition) <= max_chars:
                current["chunk"] += addition
                current["path"] = path
                current["heads"].append(path)
                continue
        for piece in split_text(text, max(max_chars - len(prefix) - 1, 200)):
            current = {"group": group, "path": path, "heads": [path], "chunk": f"{prefix}\n{piece}"}
            chunks.append(current)

    out = []
    for c in chunks:
        # The headings common to every section joined into this chunk.
        common = c["heads"][0]
        for p in c["heads"][1:]:
            n = next((i for i, (a, b) in enumerate(zip(common, p)) if a != b), min(len(common), len(p)))
            common = common[:n]
        out.append({"heading": " > ".join(t for _, t in common[1:]), "chunk": c["chunk"]})
    return out


def drop_sections(body: str, pattern: re.Pattern | None) -> str:
    """Remove every section whose heading matches pattern, including its sub-sections."""
    if not pattern:
        return body
    kept, dropping = [], 0
    for line in body.splitlines():
        m = HEADING.match(line)
        if m:
            level = len(m.group(1))
            if dropping and level <= dropping:
                dropping = 0
            if not dropping and pattern.search(m.group(2)):
                dropping = level
        if not dropping:
            kept.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()


def parent_id_for(blob_url: str) -> str:
    """The page's Markdown blob URL in URL-safe base64, '=' padding replaced by its count. Same
    form as the search indexer's own document keys, so eval/ can rebuild the page URL from it."""
    encoded = base64.urlsafe_b64encode(blob_url.encode("utf-8")).decode("ascii")
    stripped = encoded.rstrip("=")
    return f"{stripped}{len(encoded) - len(stripped)}"


def chunk_records(blob_url: str, url: str, title: str, description: str, lastmod: str, body: str,
                  max_chars: int = MAX_CHARS) -> list[dict]:
    """One search document per chunk: the fields of search/index.json, minus the vector."""
    parent = parent_id_for(blob_url)
    prefix = hashlib.sha1(parent.encode("ascii")).hexdigest()[:12]
    return [{
        "chunk_id": f"{prefix}_{parent}_pages_{n}",
        "parent_id": parent,
        "url": url,
        "title": title,
        "heading": c["heading"],
        "description": description,
        "lastmod": lastmod or None,
        # Foundry's search tool passes the model only the chunk text and title, not the url field,
        # so the address has to be in the text for the agent to cite it.
        "chunk": f"url: {url}\n{c['chunk']}",
    } for n, c in enumerate(chunk_markdown(title, body, max_chars))]


def body_lines(chunk: str) -> list[str]:
    """A chunk's lines without its url line and headings, whitespace and case ignored. The same
    section has different headings above it on a track page and on its own page."""
    return [" ".join(line.split()).lower() for line in chunk.splitlines()
            if line.strip() and not HEADING.match(line) and not line.startswith("url: ")]


def drop_repeats(pages: dict[str, list[dict]]) -> int:
    """pages maps URL -> chunk records. Removes each chunk whose every line also appears on one page
    below it in the URL tree (a track page repeats its fees-and-bookings/ page), keeping the copy on
    the more specific page. Comparing lines, not whole chunks, finds a repeat even when the sub-page
    adds a sentence or is cut elsewhere. Equal text on unrelated pages is kept: it's about
    different tracks."""
    lines = {url: {line for r in records for line in body_lines(r["chunk"])} for url, records in pages.items()}
    removed = 0
    for url, records in pages.items():
        base = url.rstrip("/") + "/"
        below = [lines[other] for other in pages if other != url and other.startswith(base)]
        kept = [r for r in records if not any(set(body_lines(r["chunk"])) <= page for page in below)]
        removed += len(records) - len(kept)
        records[:] = kept
    return removed

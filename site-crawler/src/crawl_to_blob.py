#!/usr/bin/env python3
"""
Crawl a website from its sitemap.xml with Playwright, convert each page to
clean Markdown, and upload it to Azure Blob Storage for Azure AI Search /
Foundry IQ indexing.

Features
- Sitemap index + gzipped sitemaps, include/exclude regex filters
- Renders JavaScript pages in headless Chromium (images/fonts/media blocked)
- Strips nav/footer/cookie boilerplate (trafilatura), keeps headings, tables and links
- YAML front matter (url, title, description, lastmod, section) on each Markdown file
- Writes each page a second time as search-ready chunks, split at headings (chunking.py)
- Incremental: only uploads pages whose content hash changed
- Deletes blobs for pages that disappeared from the sitemap (with safety guard)
- PDFs/Office docs linked in the sitemap are uploaded as-is (the indexer cracks them)
- Respects robots.txt and noindex by default
- --local-dir mode writes files to disk only (no Azure) for testing

Auth: DefaultAzureCredential (az login locally; user-assigned managed identity in
Azure via AZURE_CLIENT_ID).
The identity needs "Storage Blob Data Contributor" on the storage account.
"""
from __future__ import annotations

import argparse
import asyncio
import gzip
import hashlib
import json
import logging
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib import robotparser
from urllib.parse import quote, urlparse

import httpx
import lxml.html
import trafilatura
from defusedxml import ElementTree as ET
from playwright.async_api import Browser, async_playwright

from chunking import chunk_records, drop_repeats, drop_sections

log = logging.getLogger("crawler")

SM_NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
BINARY_EXTS = {".pdf", ".docx", ".doc", ".pptx", ".xlsx"}
BLOCKED_RESOURCES = {"image", "media", "font"}
USER_AGENT = os.environ.get("CRAWL_USER_AGENT") or "SiteRagLab-Crawler/1.0 (+https://anwar.nz)"


_STRIP = os.environ.get("CRAWL_STRIP_LINES")
STRIP_LINES = re.compile(_STRIP) if _STRIP else None


_DROP = os.environ.get("CRAWL_DROP_SECTIONS")
DROP_SECTIONS = re.compile(_DROP) if _DROP else None

# Content a page fetches after it opens, e.g. DOC's track alerts. When the page's HTML matches
# CRAWL_WAIT_ELEMENT, a response whose URL matches CRAWL_WAIT_RESPONSE must arrive before the page
# is read. If it doesn't, the page fails and is retried, rather than being stored without it.
_WAIT_EL, _WAIT_RESP = os.environ.get("CRAWL_WAIT_ELEMENT"), os.environ.get("CRAWL_WAIT_RESPONSE")
WAIT_ELEMENT = re.compile(_WAIT_EL) if _WAIT_EL and _WAIT_RESP else None
WAIT_RESPONSE = re.compile(_WAIT_RESP) if _WAIT_EL and _WAIT_RESP else None

HEADING_TAGS = "self::h1 or self::h2 or self::h3 or self::h4 or self::h5 or self::h6"


def main_content(html: str) -> str:
    """The page's <main> element as plain, attribute-free HTML, or the whole page if it has none.

    On pages built from nested layout components (DOC's accordions), trafilatura can't find the
    main text and falls back to a mode that silently drops every heading. Giving it only <main>,
    without the wrapper elements, avoids that. A button that holds a heading is an accordion
    title, so its heading is kept; other buttons are removed.
    """
    found = lxml.html.fromstring(html).xpath("//main")
    if not found:
        return html
    main = found[0]
    for el in list(main.iter("svg", "script", "style", "form", "iframe", "noscript")):
        el.drop_tree()
    for button in main.xpath(".//button"):
        if button.xpath(f".//*[{HEADING_TAGS}]"):
            button.drop_tag()
        else:
            button.drop_tree()
    for el in list(main.iterdescendants("div", "section", "span")):
        el.drop_tag()
    for el in main.iter():
        if isinstance(el.tag, str):
            for name in set(el.attrib) - {"href", "colspan", "rowspan"}:
                del el.attrib[name]
    main.tag = "article"
    return f"<html><body>{lxml.html.tostring(main, encoding='unicode', with_tail=False)}</body></html>"


def strip_boilerplate(body: str) -> str:
    """Drop sections whose heading matches CRAWL_DROP_SECTIONS (shared footers), then whole lines
    matching CRAWL_STRIP_LINES (site logo/header text the extractor kept)."""
    body = drop_sections(body, DROP_SECTIONS)
    if not STRIP_LINES:
        return body
    kept = [ln for ln in body.splitlines() if not STRIP_LINES.search(ln.strip())]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept))


def crawler_headers() -> dict[str, str]:
    """Optional secret header for a WAF/Cloudflare skip rule, e.g. X-Crawler-Token: <token>."""
    name, value = os.environ.get("CRAWL_HEADER_NAME"), os.environ.get("CRAWL_HEADER_VALUE")
    return {name: value} if name and value else {}


# --------------------------------------------------------------------------- sitemap
@dataclass
class SitemapEntry:
    url: str
    lastmod: str = ""


async def fetch_sitemap(client: httpx.AsyncClient, url: str, seen: set[str] | None = None) -> list[SitemapEntry]:
    seen = seen if seen is not None else set()
    if url in seen:
        return []
    seen.add(url)
    r = await client.get(url)
    r.raise_for_status()
    data = r.content
    if data[:2] == b"\x1f\x8b":  # gzipped sitemap
        data = gzip.decompress(data)
    root = ET.fromstring(data)
    kind = root.tag.rsplit("}", 1)[-1]
    entries: list[SitemapEntry] = []
    if kind == "sitemapindex":
        for loc in root.findall("sm:sitemap/sm:loc", SM_NS):
            entries += await fetch_sitemap(client, loc.text.strip(), seen)
    else:
        for u in root.findall("sm:url", SM_NS):
            loc = (u.findtext("sm:loc", namespaces=SM_NS) or "").strip()
            if loc:
                entries.append(SitemapEntry(loc, (u.findtext("sm:lastmod", namespaces=SM_NS) or "").strip()))
    return entries


async def load_robots(client: httpx.AsyncClient, site_url: str) -> robotparser.RobotFileParser | None:
    p = urlparse(site_url)
    rp = robotparser.RobotFileParser()
    try:
        r = await client.get(f"{p.scheme}://{p.netloc}/robots.txt")
        if r.status_code >= 400:
            return None
        rp.parse(r.text.splitlines())
        return rp
    except httpx.HTTPError:
        return None


# --------------------------------------------------------------------------- helpers
def blob_name_for(url: str, markdown: bool) -> str:
    """https://example.com/parking/valet/?a=1 -> example.com/parking/valet-<hash>.md"""
    p = urlparse(url)
    path = p.path.strip("/") or "index"
    path = re.sub(r"[^A-Za-z0-9/_\-.]", "-", path)
    if markdown:
        path = re.sub(r"\.(html?|aspx|php|jsp)$", "", path, flags=re.I)
    if p.query:
        path += "-" + hashlib.sha1(p.query.encode()).hexdigest()[:8]
    if markdown:
        path += ".md"
    return f"{p.hostname}/{path}"


def section_for(url: str) -> str:
    parts = [s for s in urlparse(url).path.split("/") if s]
    return parts[0] if parts else "home"


def yaml_val(v: str) -> str:
    return json.dumps(v or "", ensure_ascii=False)  # JSON strings are valid YAML scalars


def build_markdown(url: str, title: str, description: str, lastmod: str, body: str) -> str:
    fm = "\n".join([
        "---",
        f"url: {yaml_val(url)}",
        f"title: {yaml_val(title)}",
        f"description: {yaml_val(description)}",
        f"lastmod: {yaml_val(lastmod)}",
        f"section: {yaml_val(section_for(url))}",
        "---",
    ])
    heading = f"# {title}\n\n" if title and not body.lstrip().startswith("# ") else ""
    return f"{fm}\n\n{heading}{body.strip()}\n"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --------------------------------------------------------------------------- storage
class Store:
    """Blob Storage target, or a local directory when local_dir is set."""

    def __init__(self, args):
        self.local_dir = Path(args.local_dir) if args.local_dir else None
        self.args = args
        self.svc = self.cred = None

    async def __aenter__(self):
        if not self.local_dir:
            from azure.identity.aio import DefaultAzureCredential
            from azure.storage.blob.aio import BlobServiceClient
            self.cred = DefaultAzureCredential()
            self.svc = BlobServiceClient(self.args.account_url, credential=self.cred)
            self.content = self.svc.get_container_client(self.args.container)
            self.chunks = self.svc.get_container_client(self.args.chunks_container)
            self.state_c = self.svc.get_container_client(self.args.state_container)
            for c in (self.content, self.chunks, self.state_c):
                if not await c.exists():
                    await c.create_container()
        return self

    async def __aexit__(self, *exc):
        if self.svc:
            await self.svc.close()
            await self.cred.close()

    async def load_state(self) -> dict:
        try:
            if self.local_dir:
                return json.loads((self.local_dir / "_state.json").read_text())
            blob = self.state_c.get_blob_client("crawl-state.json")
            return json.loads(await (await blob.download_blob()).readall())
        except Exception:
            return {}

    async def save_state(self, state: dict):
        data = json.dumps(state, indent=1).encode()
        if self.local_dir:
            (self.local_dir / "_state.json").write_bytes(data)
        else:
            await self.state_c.upload_blob("crawl-state.json", data, overwrite=True)

    async def put(self, name: str, data: bytes, content_type: str, meta: dict):
        if self.local_dir:
            path = self.local_dir / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return
        from azure.storage.blob import ContentSettings
        await self.content.upload_blob(
            name, data, overwrite=True,
            content_settings=ContentSettings(content_type=content_type),
            metadata=meta,
        )

    def blob_url(self, name: str) -> str:
        base = "https://local" if self.local_dir else self.args.account_url.rstrip("/")
        return f"{base}/{self.args.container}/{name}"

    async def put_chunks(self, name: str, data: bytes):
        """The page's chunks, as a JSON array the search indexer reads with parsingMode jsonArray."""
        if self.local_dir:
            path = self.local_dir / "_chunks" / f"{name}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return
        from azure.storage.blob import ContentSettings
        await self.chunks.upload_blob(
            f"{name}.json", data, overwrite=True,
            content_settings=ContentSettings(content_type="application/json; charset=utf-8"))

    async def delete(self, name: str):
        """Remove a page's blob and its chunks."""
        if self.local_dir:
            (self.local_dir / name).unlink(missing_ok=True)
            (self.local_dir / "_chunks" / f"{name}.json").unlink(missing_ok=True)
            return
        for container, blob in ((self.content, name), (self.chunks, f"{name}.json")):
            try:
                await container.delete_blob(blob)
            except Exception as e:  # already gone
                log.warning("delete %s: %s", blob, e)


# --------------------------------------------------------------------------- crawling
async def wait_for_steady_text(page, quiet_s: float = 1.0, max_s: float = 15.0):
    """Wait until the page's text has stopped changing for quiet_s seconds."""
    length, quiet, waited, step = -1, 0.0, 0.0, 0.25
    while quiet < quiet_s and waited < max_s:
        now = await page.evaluate("() => (document.querySelector('main') || document.body).textContent.length")
        quiet = quiet + step if now == length else 0.0
        length = now
        await asyncio.sleep(step)
        waited += step


async def render_page(browser: Browser, url: str, timeout_ms: int) -> tuple[int, str, str, str, bool]:
    ctx = await browser.new_context(user_agent=USER_AGENT, java_script_enabled=True)
    page = await ctx.new_page()
    site_host = urlparse(url).hostname
    extra = crawler_headers()

    async def handle(route):
        req = route.request
        if req.resource_type in BLOCKED_RESOURCES:
            await route.abort()
        elif extra and urlparse(req.url).hostname == site_host:
            # send the crawler token to our own site only, never to third-party hosts
            await route.continue_(headers={**req.headers, **extra})
        else:
            await route.continue_()

    await page.route("**/*", handle)
    late_status: asyncio.Future = asyncio.get_running_loop().create_future()

    def on_response(r):
        if WAIT_RESPONSE and not late_status.done() and WAIT_RESPONSE.search(r.url):
            late_status.set_result(r.status)

    page.on("response", on_response)
    try:
        resp = await page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        try:  # give client-side rendering a moment, but don't hang on analytics polling
            await page.wait_for_load_state("networkidle", timeout=5000)
        except Exception:
            pass
        status = resp.status if resp else 0
        if status < 400 and WAIT_ELEMENT and WAIT_ELEMENT.search(await resp.text()):
            try:
                late = await asyncio.wait_for(late_status, timeout_ms / 1000)
            except asyncio.TimeoutError:
                raise RuntimeError("late content (CRAWL_WAIT_RESPONSE) never arrived") from None
            if late >= 400:
                raise RuntimeError(f"late content (CRAWL_WAIT_RESPONSE): HTTP {late}")
            await wait_for_steady_text(page)
        html = await page.content()
        title = (await page.title()).strip()
        noindex = await page.evaluate(
            "() => (document.querySelector('meta[name=robots]')?.content || '').toLowerCase().includes('noindex')")
        canonical = await page.evaluate(
            "() => document.querySelector('link[rel=canonical]')?.href || ''")
        return status, html, title, canonical, noindex
    finally:
        await ctx.close()


async def drop(url, store, state):
    """A page that is now skipped (noindex, robots, thin) shouldn't stay in the index."""
    if url in state:
        await store.delete(state.pop(url)["blob"])


async def process(entry: SitemapEntry, browser, http, store, state, args, stats, sem, robots, page_chunks):
    url = entry.url
    async with sem:
        if robots and not robots.can_fetch(USER_AGENT, url):
            stats["robots_skipped"] += 1
            await drop(url, store, state)
            return url
        is_binary = Path(urlparse(url).path).suffix.lower() in BINARY_EXTS
        for attempt in range(1, args.retries + 2):
            try:
                if is_binary:
                    r = await http.get(url)
                    r.raise_for_status()
                    data, ctype = r.content, r.headers.get("content-type", "application/octet-stream")
                    name, title = blob_name_for(url, markdown=False), Path(urlparse(url).path).name
                else:
                    status, html, title, canonical, noindex = await render_page(browser, url, args.timeout * 1000)
                    if status >= 400:
                        raise RuntimeError(f"HTTP {status}")
                    if noindex and not args.ignore_robots:
                        stats["noindex_skipped"] += 1
                        await drop(url, store, state)
                        return url
                    if canonical and canonical.rstrip("/") != url.rstrip("/"):
                        log.debug("canonical differs: %s -> %s", url, canonical)
                    body = trafilatura.extract(
                        main_content(html), url=url, output_format="markdown", include_links=True,
                        include_tables=True, include_images=False, include_comments=False,
                        favor_recall=True) or ""
                    body = strip_boilerplate(body)
                    if len(body) < args.min_chars:
                        stats["thin_skipped"] += 1
                        log.info("thin/empty content, skipped: %s", url)
                        await drop(url, store, state)
                        return url
                    meta = trafilatura.extract_metadata(html)
                    desc = (meta.description if meta else "") or ""
                    title = title or (meta.title if meta else "") or url
                    data = build_markdown(url, title, desc, entry.lastmod, body).encode("utf-8")
                    name, ctype = blob_name_for(url, markdown=True), "text/markdown; charset=utf-8"
                    page_chunks[url] = chunk_records(store.blob_url(name), url, title, desc, entry.lastmod, body)

                h = sha256(data)
                prev = state.get(url)
                if prev and prev.get("hash") == h and prev.get("blob") == name:
                    stats["unchanged"] += 1
                else:
                    await store.put(name, data, ctype, {
                        # blob metadata must be ASCII
                        "source_url": quote(url, safe=":/?=&%#~"),
                        "title": quote(title[:500]),
                        "lastmod": entry.lastmod or "",
                        "section": section_for(url),
                        "content_hash": h,
                    })
                    if prev and prev.get("blob") != name:
                        await store.delete(prev["blob"])
                    stats["uploaded"] += 1
                    log.info("uploaded %s -> %s", url, name)
                state[url] = {"blob": name, "hash": h, "lastmod": entry.lastmod,
                              "chunks_hash": prev.get("chunks_hash") if prev and prev.get("blob") == name else None,
                              "crawled": datetime.now(timezone.utc).isoformat(timespec="seconds")}
                if args.delay:
                    await asyncio.sleep(args.delay)
                return url
            except Exception as e:
                if attempt > args.retries:
                    stats["failed"] += 1
                    log.error("FAILED %s: %s", url, e)
                    return None  # keep existing blob; don't treat as removed
                await asyncio.sleep(2 * attempt)


async def write_chunks(page_chunks: dict, store, state, stats):
    """Once every page is in, drop chunks repeated from sub-pages and upload the files that changed.
    Pages that failed this run aren't in page_chunks, so their existing chunks stay as they are."""
    stats["chunks_repeated"] = drop_repeats(page_chunks)
    for url, records in page_chunks.items():
        stats["chunks"] += len(records)
        data = json.dumps(records, ensure_ascii=False, indent=1).encode("utf-8")
        h = sha256(data)
        if state[url].get("chunks_hash") != h:
            await store.put_chunks(state[url]["blob"], data)
            state[url]["chunks_hash"] = h


async def main(args):
    site_host = urlparse(args.sitemap).hostname
    extra = crawler_headers()

    async def add_crawler_header(request: httpx.Request):
        if extra and request.url.host == site_host:
            request.headers.update(extra)

    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, timeout=60, follow_redirects=True,
                                 event_hooks={"request": [add_crawler_header]}) as http:
        try:
            entries = await fetch_sitemap(http, args.sitemap)
        except httpx.HTTPStatusError as e:
            r = e.response
            if r.status_code == 403 and r.headers.get("cf-mitigated"):
                sys.exit(f"Sitemap blocked by a Cloudflare challenge ({r.url}). Ask the site owner for a WAF "
                         "skip rule and set CRAWL_HEADER_NAME / CRAWL_HEADER_VALUE.")
            raise
        dedup = {e.url: e for e in entries}
        entries = [e for e in dedup.values()
                   if (not args.include or re.search(args.include, e.url))
                   and not (args.exclude and re.search(args.exclude, e.url))]
        if args.limit:
            entries = entries[: args.limit]
        log.info("sitemap: %d URLs to crawl", len(entries))
        if not entries:
            sys.exit("No URLs found in sitemap after filtering; aborting.")

        robots = None if args.ignore_robots else await load_robots(http, args.sitemap)
        stats = dict.fromkeys(
            ["uploaded", "unchanged", "failed", "deleted", "thin_skipped", "noindex_skipped", "robots_skipped",
             "chunks", "chunks_repeated"], 0)

        async with Store(args) as store, async_playwright() as pw:
            if store.local_dir:
                store.local_dir.mkdir(parents=True, exist_ok=True)
            state = await store.load_state()
            browser = await pw.chromium.launch(args=["--disable-dev-shm-usage"])  # small /dev/shm in containers
            sem = asyncio.Semaphore(args.concurrency)
            page_chunks: dict[str, list[dict]] = {}
            try:
                await asyncio.gather(*[
                    process(e, browser, http, store, state, args, stats, sem, robots, page_chunks) for e in entries])
                await write_chunks(page_chunks, store, state, stats)
            finally:
                await browser.close()

            # Remove pages that CRAWL_EXCLUDE now skips. That is a deliberate setting, not a sign of a
            # broken sitemap, so it applies even when include/limit turn off the deletes below.
            for u in [u for u in state if args.exclude and re.search(args.exclude, u)]:
                await store.delete(state.pop(u)["blob"])
                stats["deleted"] += 1
                log.info("deleted (excluded): %s", u)

            # Remove pages that are no longer in the sitemap (or now skipped)
            live = {e.url for e in entries}
            gone = [u for u in state if u not in live]
            if not args.limit and not args.include and gone:
                if len(gone) > max(5, args.max_delete_ratio * len(state)):
                    log.error("Refusing to delete %d blobs (> %.0f%% of index). Check the sitemap, "
                              "or raise --max-delete-ratio.", len(gone), args.max_delete_ratio * 100)
                else:
                    for u in gone:
                        await store.delete(state.pop(u)["blob"])
                        stats["deleted"] += 1
                        log.info("deleted (no longer in sitemap): %s", u)
            await store.save_state(state)

    log.info("done: %s", json.dumps(stats))
    if stats["failed"]:
        sys.exit(2)


def _env(name, default=None):
    v = os.environ.get(name)
    return v if v not in (None, "") else default


def parse_args(argv=None):
    """Every option can also come from an environment variable (used by the Container Apps Job)."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sitemap", default=_env("SITEMAP_URL"), help="Sitemap URL (index or urlset) [SITEMAP_URL]")
    ap.add_argument("--account-url", default=_env("STORAGE_ACCOUNT_URL"),
                    help="https://<account>.blob.core.windows.net [STORAGE_ACCOUNT_URL]")
    ap.add_argument("--container", default=_env("CONTENT_CONTAINER", "website-content"), help="[CONTENT_CONTAINER]")
    ap.add_argument("--chunks-container", default=_env("CHUNKS_CONTAINER", "website-chunks"),
                    help="Search-ready chunks, read by the search indexer [CHUNKS_CONTAINER]")
    ap.add_argument("--state-container", default=_env("STATE_CONTAINER", "crawl-state"),
                    help="Separate container so the state file isn't indexed [STATE_CONTAINER]")
    ap.add_argument("--local-dir", help="Write to this folder instead of Blob Storage (testing)")
    ap.add_argument("--include", default=_env("CRAWL_INCLUDE"), help="Regex: only crawl matching URLs [CRAWL_INCLUDE]")
    ap.add_argument("--exclude", default=_env("CRAWL_EXCLUDE"),
                    help="Regex: skip matching URLs, e.g. '/(search|login|cart)' [CRAWL_EXCLUDE]")
    ap.add_argument("--concurrency", type=int, default=int(_env("CRAWL_CONCURRENCY", 4)), help="[CRAWL_CONCURRENCY]")
    ap.add_argument("--delay", type=float, default=float(_env("CRAWL_DELAY", 0.5)),
                    help="Seconds to pause per page per worker [CRAWL_DELAY]")
    ap.add_argument("--timeout", type=int, default=45, help="Page load timeout (s)")
    ap.add_argument("--retries", type=int, default=2)
    ap.add_argument("--min-chars", type=int, default=int(_env("CRAWL_MIN_CHARS", 200)),
                    help="Skip pages with less extracted text [CRAWL_MIN_CHARS]")
    ap.add_argument("--limit", type=int, default=int(_env("CRAWL_LIMIT", 0)),
                    help="Crawl only the first N URLs (testing; disables deletes) [CRAWL_LIMIT]")
    ap.add_argument("--max-delete-ratio", type=float, default=float(_env("CRAWL_MAX_DELETE_RATIO", 0.2)),
                    help="Abort deletes if more than this fraction of pages vanished [CRAWL_MAX_DELETE_RATIO]")
    ap.add_argument("--ignore-robots", action="store_true",
                    default=_env("CRAWL_IGNORE_ROBOTS", "false").lower() == "true",
                    help="Ignore robots.txt and meta noindex [CRAWL_IGNORE_ROBOTS=true]")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    if not args.sitemap:
        ap.error("--sitemap (or SITEMAP_URL) is required")
    if not args.local_dir and not args.account_url:
        ap.error("--account-url (or STORAGE_ACCOUNT_URL) is required unless --local-dir is set")
    return args


if __name__ == "__main__":
    a = parse_args()
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("azure").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    asyncio.run(main(a))

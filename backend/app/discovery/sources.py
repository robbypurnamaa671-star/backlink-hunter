"""Domain discovery from free, terms-compliant sources.

* Search *query generation*: the app builds targeted queries and links that
  open in your own browser. It never fetches or scrapes search engine results.
* CSV / TXT import.
* Common Crawl index lookups for a given domain (public, free, slow).
"""
from __future__ import annotations

import csv
import io
import json
from typing import Optional
from urllib.parse import quote_plus

import httpx

from app.config import settings
from app.scanner.domains import dedupe_domains

QUERY_TEMPLATES: list[tuple[str, str]] = [
    ('"{kw}" "write for us"', "guest_post"),
    ('"{kw}" "guest post guidelines"', "guest_post"),
    ('"{kw}" intitle:"write for us"', "guest_post"),
    ('"{kw}" inurl:write-for-us', "guest_post"),
    ('"{kw}" "become a contributor"', "editorial"),
    ('"{kw}" "submission guidelines"', "editorial"),
    ('"{kw}" "contributor guidelines"', "editorial"),
    ('"{kw}" "submit an article"', "editorial"),
    ('"{kw}" "useful resources" OR "helpful links"', "resource_page"),
    ('"{kw}" inurl:resources "suggest a resource"', "resource_page"),
    ('"{kw}" "submit your site" directory', "directory"),
    ('"{kw}" "add your business" directory', "directory"),
    ('"{kw}" "submit a link" community', "community"),
    ('"{kw}" "partner with us"', "partnership"),
]
QUERY_TEMPLATES_ID: list[tuple[str, str]] = [
    ('"{kw}" "kirim artikel"', "guest_post"),
    ('"{kw}" "menulis untuk kami"', "guest_post"),
    ('"{kw}" "jadi kontributor"', "editorial"),
    ('"{kw}" "kirim tulisan"', "editorial"),
]


def generate_queries(keywords: list[str], niche: Optional[str] = None, language: Optional[str] = None,
                     types: Optional[list[str]] = None) -> list[dict]:
    terms = [k.strip() for k in keywords if k.strip()]
    if niche and niche.strip() and niche.strip().lower() not in [t.lower() for t in terms]:
        terms.insert(0, niche.strip())
    templates = list(QUERY_TEMPLATES)
    if (language or "").lower() in ("id", "ms"):
        templates = QUERY_TEMPLATES_ID + templates
    out: list[dict] = []
    for term in terms:
        for tpl, kind in templates:
            if types and kind not in types:
                continue
            q = tpl.format(kw=term)
            enc = quote_plus(q)
            out.append({
                "keyword": term,
                "type": kind,
                "query": q,
                "links": {
                    "google": f"https://www.google.com/search?q={enc}",
                    "bing": f"https://www.bing.com/search?q={enc}",
                    "duckduckgo": f"https://duckduckgo.com/?q={enc}",
                },
            })
    return out


def parse_import(content: bytes, filename: str = "") -> tuple[list[str], list[str]]:
    """Read domains or URLs from CSV/TXT. Returns (unique domains, invalid lines)."""
    text = content.decode("utf-8-sig", errors="replace")
    values: list[str] = []
    if filename.lower().endswith(".csv") or ("," in text.splitlines()[0] if text.strip() else False):
        rows = list(csv.reader(io.StringIO(text)))
        if not rows:
            return [], []
        header = [h.strip().lower() for h in rows[0]]
        col = None
        for name in ("domain", "url", "website", "site", "host", "source url", "referring page url", "page"):
            if name in header:
                col = header.index(name)
                break
        start = 1 if col is not None else 0
        if col is None:
            # No recognisable header: take the first column, skip the header row if it isn't a domain.
            col = 0
            from app.scanner.domains import normalize_domain

            if rows and normalize_domain(rows[0][0] if rows[0] else "") is None:
                start = 1
        for row in rows[start:]:
            if len(row) > col:
                values.append(row[col])
    else:
        for line in text.splitlines():
            for part in line.replace(";", ",").split(","):
                values.append(part)
    return dedupe_domains(values)


CC_COLLINFO = "https://index.commoncrawl.org/collinfo.json"
CC_PATTERN = r".*(write-for-us|guest-post|contribut|submission|submit-|resources|partner).*"


async def commoncrawl_pages(domain: str, limit: int = 50, transport: Optional[httpx.AsyncBaseTransport] = None) -> dict:
    """List archived URLs on `domain` that look like opportunity pages, using the
    latest Common Crawl index. One request to collinfo, one to the index."""
    headers = {"User-Agent": settings.user_agent}
    async with httpx.AsyncClient(timeout=httpx.Timeout(60), headers=headers, transport=transport) as client:
        try:
            info = (await client.get(CC_COLLINFO)).json()
        except (httpx.HTTPError, ValueError) as exc:
            return {"ok": False, "error": f"Common Crawl index unavailable: {type(exc).__name__}", "urls": []}
        if not info:
            return {"ok": False, "error": "No Common Crawl collections listed", "urls": []}
        latest = info[0]
        params = {
            "url": f"{domain}/*",
            "output": "json",
            "filter": [f"~url:{CC_PATTERN}", "status:200"],
            "fl": "url,timestamp,status",
            "limit": str(limit * 4),
        }
        try:
            resp = await client.get(latest["cdx-api"], params=params)
        except httpx.HTTPError as exc:
            return {"ok": False, "error": f"Common Crawl query failed: {type(exc).__name__}", "urls": []}
        if resp.status_code == 404:
            return {"ok": True, "collection": latest.get("id"), "urls": []}
        if resp.status_code != 200:
            return {"ok": False, "error": f"Common Crawl returned HTTP {resp.status_code}", "urls": []}
        seen: dict[str, str] = {}
        for line in resp.text.splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            u = row.get("url")
            if u and u not in seen:
                seen[u] = row.get("timestamp", "")
            if len(seen) >= limit:
                break
        return {
            "ok": True,
            "collection": latest.get("id"),
            "urls": [{"url": u, "captured": ts} for u, ts in seen.items()],
        }

"""XML sitemap discovery and parsing (bounded so huge sites stay cheap)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from app.crawler.fetcher import PoliteFetcher, RobotsInfo

LOC_RE = re.compile(r"<loc>\s*(.*?)\s*</loc>", re.I | re.S)


@dataclass
class SitemapResult:
    found: bool = False
    sitemap_urls: list[str] = field(default_factory=list)
    page_urls: list[str] = field(default_factory=list)
    truncated: bool = False


def parse_sitemap(xml: str) -> tuple[list[str], list[str]]:
    """Return (child sitemaps, page urls)."""
    low = xml[:3000].lower()
    locs = [l.strip() for l in LOC_RE.findall(xml)]
    if not locs:
        try:
            soup = BeautifulSoup(xml, "xml")
            locs = [l.get_text(strip=True) for l in soup.find_all("loc")]
        except Exception:  # pragma: no cover
            locs = []
    locs = [l.replace("&amp;", "&") for l in locs if l]
    if "<sitemapindex" in low:
        return locs, []
    return [], locs


async def discover_sitemaps(
    fetcher: PoliteFetcher,
    base_url: str,
    robots: RobotsInfo,
    *,
    max_sitemaps: int = 4,
    max_urls: int = 5000,
) -> SitemapResult:
    result = SitemapResult()
    queue = list(dict.fromkeys(robots.sitemaps)) or [urljoin(base_url, "/sitemap.xml"), urljoin(base_url, "/sitemap_index.xml")]
    fetched = 0
    seen: set[str] = set()
    while queue and fetched < max_sitemaps:
        sm = queue.pop(0)
        if sm in seen:
            continue
        seen.add(sm)
        if sm.lower().endswith(".gz"):
            continue  # compressed sitemaps are skipped to keep requests light
        res = await fetcher.fetch(sm, max_redirects=3)
        fetched += 1
        if not res.ok or ("xml" not in res.content_type and "<urlset" not in res.text[:2000] and "<sitemapindex" not in res.text[:2000]):
            continue
        children, pages = parse_sitemap(res.text)
        if children or pages:
            result.found = True
            result.sitemap_urls.append(sm)
        queue.extend(c for c in children if c not in seen)
        for p in pages:
            if len(result.page_urls) >= max_urls:
                result.truncated = True
                break
            result.page_urls.append(p)
        if result.truncated:
            break
    if queue and fetched >= max_sitemaps:
        result.truncated = True
    return result

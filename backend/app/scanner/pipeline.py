"""Scan one domain: homepage, robots.txt, sitemaps, a few key pages,
opportunity pages, DNS and RDAP. Network work only; saving is done by the caller."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any, Optional
from urllib.parse import urljoin, urlsplit

from app.config import settings
from app.crawler.fetcher import FetchResult, PoliteFetcher, RobotsInfo
from app.crawler.render import render_html
from app.crawler.sitemap import SitemapResult, discover_sitemaps
from app.opportunities.detector import COMMON_PATHS, Verification, find_candidates, verify_page
from app.scanner.classify import detect_category, detect_country, detect_language
from app.scanner.html import PageInfo, is_crawlable_link, parse_page
from app.scanner.lookups import DnsResult, RdapClient, RdapResult, resolve_dns

KEY_PAGES = {
    "about": re.compile(r"(^|/)(about|about-us|who-we-are|our-story|tentang|tentang-kami)(/|$)|\babout( us)?\b", re.I),
    "contact": re.compile(r"(^|/)(contact|contact-us|get-in-touch|kontak|hubungi-kami)(/|$)|\bcontact( us)?\b", re.I),
    "privacy": re.compile(r"(^|/)(privacy|privacy-policy|kebijakan-privasi)(/|$)|\bprivacy\b", re.I),
    "terms": re.compile(r"(^|/)(terms|terms-of-service|terms-and-conditions|tos|syarat)(/|$)|\bterms\b", re.I),
    "editorial_policy": re.compile(r"(editorial[-_ ]?(policy|standards|guidelines)|corrections[-_ ]?policy|fact[-_ ]?check)", re.I),
}

SPAM_TERMS = [
    "casino", "slot gacor", "slot online", "judi", "togel", "betting", "sportsbook", "poker online",
    "viagra", "cialis", "payday loan", "escort", "porn", "xxx", "essay writing service",
    "buy followers", "replica watches", "cbd gummies",
]
LINK_SALE_TERMS = [
    "buy backlinks", "buy guest post", "sponsored post price", "guest post price", "link insertion",
    "niche edit", "dofollow backlink for sale", "paid guest post", "pbn", "sell links",
]
SPONSORED_LABELS = re.compile(r"\b(sponsored (post|content|by)|paid (post|partnership)|advertorial)\b", re.I)


@dataclass
class ScanOutcome:
    domain: str
    status: str = "scanned"  # scanned|failed|blocked
    fields: dict[str, Any] = field(default_factory=dict)
    signals: dict[str, Any] = field(default_factory=dict)
    opportunities: list[Verification] = field(default_factory=list)
    pages: list[PageInfo] = field(default_factory=list)
    pages_fetched: int = 0
    duration_ms: int = 0
    message: Optional[str] = None


async def _fetch_homepage(fetcher: PoliteFetcher, domain: str) -> tuple[Optional[FetchResult], bool, list[str]]:
    """Try https://domain, https://www.domain, then http. Returns (result, https_ok, attempts)."""
    attempts: list[str] = []
    https_ok = False
    last: Optional[FetchResult] = None
    for url in (f"https://{domain}/", f"https://www.{domain}/", f"http://{domain}/", f"http://www.{domain}/"):
        attempts.append(url)
        res = await fetcher.fetch(url)
        last = res
        if res.blocked_by_robots:
            return res, https_ok, attempts
        if res.status is not None:
            if urlsplit(res.final_url).scheme == "https" and res.status < 500:
                https_ok = True
            if res.status < 500:
                return res, https_ok, attempts
    return last, https_ok, attempts


def _pick_key_pages(home: PageInfo) -> dict[str, str]:
    found: dict[str, str] = {}
    for link in home.internal_links:
        if not is_crawlable_link(link.url):
            continue
        path = urlsplit(link.url).path
        for name, pat in KEY_PAGES.items():
            if name not in found and (pat.search(path) or (link.text and pat.search(link.text) and len(link.text) < 40)):
                found[name] = link.url
    return found


def _pick_content_pages(home: PageInfo, exclude: set[str], n: int) -> list[str]:
    """Pick article-like internal pages (deep, slug-like paths) to judge content quality."""
    picks: list[str] = []
    for link in home.internal_links:
        url = link.url
        if url in exclude or not is_crawlable_link(url):
            continue
        path = urlsplit(url).path.strip("/")
        if not path or "?" in url:
            continue
        slug = path.split("/")[-1]
        if slug.count("-") >= 2 or re.search(r"/\d{4}/\d{2}/", "/" + path + "/"):
            if not re.search(r"(tag|category|author|page|login|cart|wp-)", path, re.I):
                picks.append(url)
        if len(picks) >= n:
            break
    return picks


def _keyword_hits(pages: list[PageInfo], keywords: list[str]) -> dict[str, int]:
    blob = " ".join(
        " ".join([p.title or "", p.meta_description or "", " ".join(p.headings[:40]), p.text[:20000]]) for p in pages
    ).lower()
    return {k: blob.count(k) for k in keywords if k}


async def scan_domain(
    domain: str,
    fetcher: PoliteFetcher,
    *,
    rdap: Optional[RdapClient] = None,
    keywords: Optional[list[str]] = None,
    max_pages: Optional[int] = None,
    do_rdap: bool = True,
    probe_common_paths: bool = True,
) -> ScanOutcome:
    t0 = time.monotonic()
    start_requests = fetcher.request_count
    max_pages = max_pages or settings.max_pages_per_domain
    out = ScanOutcome(domain=domain)
    f = out.fields

    dns: DnsResult = await resolve_dns(domain)
    if not dns.resolves:
        www = await resolve_dns(f"www.{domain}")
        if www.resolves:
            dns = www
    f["dns_resolves"] = dns.resolves
    f["ip_addresses"] = dns.addresses or None

    rdap_res: Optional[RdapResult] = None
    if do_rdap:
        rdap_res = await (rdap or RdapClient()).lookup(domain)
        f["rdap_status"] = rdap_res.status
        f["registration_date"] = rdap_res.registration_date
        f["registrar"] = rdap_res.registrar

    if not dns.resolves:
        out.status = "failed"
        out.message = f"DNS does not resolve ({dns.error})"
        f["error"] = out.message
        out.duration_ms = int((time.monotonic() - t0) * 1000)
        return out

    home_res, https_ok, _ = await _fetch_homepage(fetcher, domain)
    f["https_available"] = https_ok
    if home_res is None:
        out.status = "failed"
        out.message = "No response from website"
        f["error"] = out.message
        return out
    base = f"{urlsplit(home_res.final_url).scheme}://{urlsplit(home_res.final_url).netloc}"
    robots: RobotsInfo = await fetcher.robots_for(base + "/")
    f["robots_txt_found"] = robots.found
    f["robots_allows_crawl"] = robots.allows(base + "/", fetcher.user_agent)
    f["final_url"] = home_res.final_url
    f["http_status"] = home_res.status
    f["response_ms"] = home_res.elapsed_ms

    if home_res.blocked_by_robots:
        out.status = "blocked"
        out.message = home_res.blocked_reason
        f["blocked_reason"] = home_res.blocked_reason
        out.pages_fetched = fetcher.request_count - start_requests
        out.duration_ms = int((time.monotonic() - t0) * 1000)
        return out
    if home_res.error or home_res.status is None:
        out.status = "failed"
        out.message = home_res.error or "No response"
        f["error"] = out.message
        out.pages_fetched = fetcher.request_count - start_requests
        out.duration_ms = int((time.monotonic() - t0) * 1000)
        return out
    if home_res.blocked_reason:
        out.status = "blocked"
        out.message = home_res.blocked_reason
        f["blocked_reason"] = home_res.blocked_reason
    if home_res.status >= 400 or not home_res.is_html:
        if out.status != "blocked":
            out.status = "failed"
            out.message = f"Homepage returned HTTP {home_res.status}" if home_res.status >= 400 else "Homepage is not HTML"
            f["error"] = out.message
        out.pages_fetched = fetcher.request_count - start_requests
        out.duration_ms = int((time.monotonic() - t0) * 1000)
        return out

    home = parse_page(home_res.text, home_res.final_url)
    rendered = False
    if home.word_count < 50 and home.script_count >= 8:
        html = await render_html(home_res.final_url)
        if html:
            home = parse_page(html, home_res.final_url)
            rendered = True
    f["rendered_with_browser"] = rendered
    out.pages.append(home)
    f["title"] = home.title
    f["meta_description"] = home.meta_description
    f["meta_noindex"] = home.noindex or "noindex" in home_res.headers.get("x-robots-tag", "").lower()

    sitemap: SitemapResult = await discover_sitemaps(fetcher, base + "/", robots)
    f["sitemap_found"] = sitemap.found
    f["sitemap_url_count"] = len(sitemap.page_urls) if sitemap.found else None

    budget = max(0, max_pages - 1)
    fetched_pages: dict[str, PageInfo] = {home_res.final_url: home}
    statuses: list[int] = [home_res.status]

    async def get_page(url: str, probe: bool = False) -> tuple[Optional[PageInfo], Optional[int]]:
        """Fetch one page within the budget. Probes of guessed URLs don't count towards error stats."""
        nonlocal budget
        if budget <= 0:
            return None, None
        budget -= 1
        res = await fetcher.fetch(url)
        if res.status is not None and not probe:
            statuses.append(res.status)
        if not res.ok or not res.is_html:
            return None, res.status
        page = parse_page(res.text, res.final_url)
        fetched_pages[res.final_url] = page
        return page, res.status

    key_pages = _pick_key_pages(home)
    found_key: dict[str, bool] = {k: k in key_pages for k in KEY_PAGES}
    for name in ("contact", "about", "editorial_policy"):
        if name in key_pages:
            page, _ = await get_page(key_pages[name])
            if page:
                out.pages.append(page)

    # Opportunity candidates from homepage, key pages and sitemap URLs
    all_links = [l for p in out.pages for l in p.internal_links]
    candidates = find_candidates(all_links, sitemap.page_urls)
    linked_urls = {l.url for l in all_links}
    verifications: list[Verification] = []
    checked: set[str] = set()
    for url, cscore in candidates:
        if budget <= 1:
            break
        page, status = await get_page(url, probe=url not in linked_urls)
        checked.add(url)
        if page is None:
            continue
        v = verify_page(page, status, cscore)
        if v.opportunity_type != "unknown" or v.accepts_submissions == "yes" or v.confidence >= 0.25:
            verifications.append(v)
    if probe_common_paths and not any(v.opportunity_type in ("guest_post", "editorial") for v in verifications):
        for path in COMMON_PATHS[:2]:
            url = urljoin(base + "/", path)
            if url in checked or budget <= 1:
                continue
            page, status = await get_page(url, probe=True)
            if page is None:
                continue
            v = verify_page(page, status, 6)
            if v.opportunity_type != "unknown" and v.confidence >= 0.25:
                verifications.append(v)
    out.opportunities = verifications

    # A few content pages for quality analysis
    content_urls = _pick_content_pages(home, set(fetched_pages), min(3, max(0, budget)))
    content_pages: list[PageInfo] = []
    for url in content_urls:
        page, _ = await get_page(url)
        if page:
            content_pages.append(page)
    out.pages.extend(content_pages)

    all_pages = list(fetched_pages.values())
    internal_urls = {l.url for p in all_pages for l in p.internal_links if is_crawlable_link(l.url)}
    external_urls = {l.url for p in all_pages for l in p.external_links}
    f["internal_pages_count"] = max(len(internal_urls), len(sitemap.page_urls))
    f["external_links_count"] = len(external_urls)

    emails: list[str] = []
    for p in all_pages:
        for e in p.emails:
            if e not in emails:
                emails.append(e)
    f["contact_emails"] = emails[:15] or None
    contact_pages = [key_pages[k] for k in ("contact", "about") if k in key_pages]
    f["contact_pages"] = contact_pages or None
    socials: list[str] = []
    for p in all_pages:
        for s in p.social_links:
            if s not in socials:
                socials.append(s)
    f["social_links"] = socials[:15] or None
    f["guideline_pages"] = [
        v.url for v in verifications if v.opportunity_type in ("guest_post", "editorial") and v.accepts_submissions != "no"
    ] or None

    lang, lang_src = detect_language(home, home_res.headers.get("content-language"))
    f["language"], f["language_source"] = lang, lang_src
    country, country_src = detect_country(domain, out.pages)
    f["country"], f["country_source"] = country, country_src
    category, cat_scores = detect_category(out.pages)
    f["category"] = category

    # ---- signals for the quality / spam analyzer
    content_wc = [p.word_count for p in content_pages]
    home_ext_hosts = {urlsplit(l.url).hostname for l in home.external_links}
    ext_links_home = home.external_links
    nofollow_home = sum(1 for l in ext_links_home if {"nofollow", "sponsored", "ugc"} & set(l.rel))
    blob = " ".join(p.text.lower()[:30000] for p in all_pages)
    anchor_blob = " ".join(l.text.lower() for p in all_pages for l in p.external_links)
    out.signals = {
        "home_word_count": home.word_count,
        "home_paragraphs": home.paragraph_count,
        "home_headings": len(home.headings),
        "content_pages_sampled": len(content_pages),
        "content_avg_words": int(sum(content_wc) / len(content_wc)) if content_wc else None,
        "content_avg_paragraphs": (
            round(sum(p.paragraph_count for p in content_pages) / len(content_pages), 1) if content_pages else None
        ),
        "has_title": bool(home.title),
        "has_meta_description": bool(home.meta_description),
        "has_canonical": bool(home.canonical),
        "key_pages": found_key,
        "has_author": any(p.has_author for p in all_pages),
        "has_article": any(p.has_article for p in all_pages),
        "has_comments": any(p.has_comments for p in all_pages),
        "has_newsletter": any(p.has_newsletter for p in all_pages),
        "has_rss": any(p.has_rss for p in all_pages),
        "social_count": len(socials),
        "home_external_links": len(ext_links_home),
        "home_external_hosts": len(home_ext_hosts),
        "home_internal_links": len(home.internal_links),
        "home_nofollow_ratio": round(nofollow_home / len(ext_links_home), 2) if ext_links_home else None,
        "spam_terms": sorted({t for t in SPAM_TERMS if t in blob or t in anchor_blob}),
        "link_sale_terms": sorted({t for t in LINK_SALE_TERMS if t in blob}),
        "sponsored_labels": len(SPONSORED_LABELS.findall(blob)),
        "status_codes": statuses,
        "error_ratio": round(sum(1 for s in statuses if s >= 400) / len(statuses), 2) if statuses else None,
        "keyword_hits": _keyword_hits(out.pages, keywords or []),
        "keywords_checked": keywords or [],
        "category_scores": cat_scores,
        "js_heavy": home.word_count < 50 and home.script_count >= 8,
        "sitemap_truncated": sitemap.truncated,
        "paid_opportunity": any(v.paid_only for v in verifications),
    }
    f["signals"] = out.signals
    out.pages_fetched = fetcher.request_count - start_requests
    out.duration_ms = int((time.monotonic() - t0) * 1000)
    if out.status == "scanned":
        out.message = f"Scanned {len(all_pages)} pages, {len(verifications)} opportunity page(s)"
    return out

"""Extract structured information from one HTML page."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urldefrag, urljoin, urlsplit

from bs4 import BeautifulSoup

from app.scanner.domains import same_site

EMAIL_RE = re.compile(r"(?<![\w.+-])([a-z0-9][a-z0-9._%+-]{0,63}@[a-z0-9.-]+\.[a-z]{2,24})(?![\w-])", re.I)
OBFUSCATED_EMAIL_RE = re.compile(
    r"([a-z0-9._%+-]{1,64})\s*[\[\(\{]\s*at\s*[\]\)\}]\s*([a-z0-9-]+(?:\s*[\[\(\{]\s*dot\s*[\]\)\}]\s*[a-z0-9-]+)+)",
    re.I,
)
IGNORED_EMAIL_PARTS = ("example.", "domain.com", "sentry", "wixpress", "@2x", ".png", ".jpg", ".webp", ".gif", ".svg")
SOCIAL_HOSTS = (
    "facebook.com",
    "twitter.com",
    "x.com",
    "instagram.com",
    "linkedin.com",
    "youtube.com",
    "tiktok.com",
    "pinterest.com",
    "threads.net",
    "mastodon.social",
    "bsky.app",
    "reddit.com",
    "medium.com",
    "github.com",
)
SKIP_EXTENSIONS = (
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".pdf", ".zip", ".mp4", ".mp3", ".css", ".js",
    ".ico", ".woff", ".woff2", ".xml", ".rss", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".exe", ".dmg",
)


@dataclass
class Link:
    url: str
    text: str
    rel: list[str]


@dataclass
class PageInfo:
    url: str
    title: Optional[str] = None
    meta_description: Optional[str] = None
    html_lang: Optional[str] = None
    meta_robots: Optional[str] = None
    canonical: Optional[str] = None
    og_locale: Optional[str] = None
    hreflangs: list[str] = field(default_factory=list)
    h1: list[str] = field(default_factory=list)
    headings: list[str] = field(default_factory=list)
    text: str = ""
    word_count: int = 0
    paragraph_count: int = 0
    internal_links: list[Link] = field(default_factory=list)
    external_links: list[Link] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    social_links: list[str] = field(default_factory=list)
    has_form: bool = False
    has_comments: bool = False
    has_newsletter: bool = False
    has_rss: bool = False
    has_author: bool = False
    has_article: bool = False
    schema_countries: list[str] = field(default_factory=list)
    schema_types: list[str] = field(default_factory=list)
    script_count: int = 0

    @property
    def noindex(self) -> bool:
        return bool(self.meta_robots and "noindex" in self.meta_robots.lower())


def _clean(s: Optional[str]) -> Optional[str]:
    if s is None:
        return None
    s = re.sub(r"\s+", " ", s).strip()
    return s or None


def extract_emails(text: str) -> list[str]:
    found: list[str] = []
    for m in EMAIL_RE.findall(text):
        found.append(m.lower().rstrip("."))
    for user, dom in OBFUSCATED_EMAIL_RE.findall(text):
        dom = re.sub(r"\s*[\[\(\{]\s*dot\s*[\]\)\}]\s*", ".", dom, flags=re.I)
        found.append(f"{user}@{dom}".lower())
    out: list[str] = []
    for e in found:
        if any(p in e for p in IGNORED_EMAIL_PARTS):
            continue
        if e not in out:
            out.append(e)
    return out


def _schema_walk(obj, countries: list[str], types: list[str]) -> None:
    if isinstance(obj, dict):
        t = obj.get("@type")
        if isinstance(t, str):
            types.append(t)
        elif isinstance(t, list):
            types.extend(x for x in t if isinstance(x, str))
        c = obj.get("addressCountry")
        if isinstance(c, str) and c.strip():
            countries.append(c.strip())
        elif isinstance(c, dict) and isinstance(c.get("name"), str):
            countries.append(c["name"].strip())
        for v in obj.values():
            _schema_walk(v, countries, types)
    elif isinstance(obj, list):
        for v in obj:
            _schema_walk(v, countries, types)


def parse_page(html: str, url: str) -> PageInfo:
    soup = BeautifulSoup(html, "lxml")
    info = PageInfo(url=url)
    host = urlsplit(url).hostname or ""

    if soup.title and soup.title.string:
        info.title = _clean(soup.title.string)
    for meta in soup.find_all("meta"):
        name = (meta.get("name") or meta.get("property") or "").lower()
        content = meta.get("content")
        if not content:
            continue
        if name == "description" and not info.meta_description:
            info.meta_description = _clean(content)
        elif name == "robots":
            info.meta_robots = content.lower()
        elif name == "og:locale":
            info.og_locale = content
        elif name == "og:description" and not info.meta_description:
            info.meta_description = _clean(content)
    html_tag = soup.find("html")
    if html_tag and html_tag.get("lang"):
        info.html_lang = html_tag.get("lang").strip()
    for link in soup.find_all("link"):
        rel = [r.lower() for r in (link.get("rel") or [])]
        if "canonical" in rel and link.get("href"):
            info.canonical = urljoin(url, link["href"])
        if "alternate" in rel and link.get("hreflang"):
            info.hreflangs.append(link["hreflang"])
        if "alternate" in rel and any(x in (link.get("type") or "") for x in ("rss", "atom")):
            info.has_rss = True
        if "author" in rel:
            info.has_author = True

    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
        except (ValueError, TypeError):
            continue
        _schema_walk(data, info.schema_countries, info.schema_types)
    if any(t in ("Article", "BlogPosting", "NewsArticle") for t in info.schema_types):
        info.has_article = True
    if any(t == "Person" for t in info.schema_types):
        info.has_author = True
    info.script_count = len(soup.find_all("script"))

    # Mailto links before we strip anything
    emails: list[str] = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.lower().startswith("mailto:"):
            addr = href[7:].split("?")[0].strip().lower()
            if "@" in addr and addr not in emails:
                emails.append(addr)

    info.has_form = soup.find("form") is not None
    lower_html = html.lower()
    info.has_comments = any(k in lower_html for k in ('id="comments"', "class=\"comments", "comment-respond", "disqus_thread", "commentlist"))
    info.has_newsletter = any(k in lower_html for k in ("newsletter", "subscribe"))
    if soup.find("article") is not None:
        info.has_article = True
    if soup.find(attrs={"rel": "author"}) or soup.find(class_=re.compile(r"\bauthor\b|byline", re.I)):
        info.has_author = True

    for tag in soup(["script", "style", "noscript", "template", "svg"]):
        tag.decompose()

    for h in soup.find_all(["h1", "h2", "h3"]):
        t = _clean(h.get_text(" "))
        if t:
            info.headings.append(t[:200])
            if h.name == "h1":
                info.h1.append(t[:200])
    info.paragraph_count = sum(1 for p in soup.find_all("p") if len((p.get_text() or "").split()) >= 8)

    seen: set[str] = set()
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:", "data:")):
            continue
        absolute, _ = urldefrag(urljoin(url, href))
        parts = urlsplit(absolute)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            continue
        rel = [r.lower() for r in (a.get("rel") or [])]
        text = _clean(a.get_text(" ")) or _clean(a.get("title")) or ""
        link = Link(url=absolute, text=text[:200], rel=rel)
        if same_site(parts.hostname, host):
            if absolute not in seen:
                info.internal_links.append(link)
        else:
            info.external_links.append(link)
            h = parts.hostname.lower().removeprefix("www.")
            if any(h == s or h.endswith("." + s) for s in SOCIAL_HOSTS) and absolute not in info.social_links:
                info.social_links.append(absolute)
        seen.add(absolute)

    body = soup.body or soup
    info.text = _clean(body.get_text(" ")) or ""
    info.word_count = len(info.text.split())
    for e in extract_emails(info.text):
        if e not in emails:
            emails.append(e)
    info.emails = emails[:20]
    return info


def is_crawlable_link(url: str) -> bool:
    path = urlsplit(url).path.lower()
    return not path.endswith(SKIP_EXTENSIONS)

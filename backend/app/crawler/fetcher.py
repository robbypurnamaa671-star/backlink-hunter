"""Polite HTTP fetcher.

Rules enforced here for every request the app makes to a website:

* robots.txt is fetched first and obeyed (RFC 9309: 4xx = no rules, 5xx or
  network error = treat the whole site as disallowed).
* ``Crawl-delay`` is honoured when it is longer than our own delay.
* A minimum delay between requests to the same host, and a global cap on
  concurrent requests.
* A descriptive User-Agent.
* Redirects are followed manually so every hop is checked against robots.txt.
* No cookies, no form submission, no CAPTCHA or paywall bypass. A 401, 403,
  429 or challenge page is recorded as blocked and left alone.
"""
from __future__ import annotations

import asyncio
import time
import urllib.robotparser
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urljoin, urlsplit

import httpx

from app.config import settings

TEXT_TYPES = ("text/html", "application/xhtml", "text/xml", "application/xml", "text/plain", "application/rss")


@dataclass
class FetchResult:
    url: str
    final_url: str
    status: Optional[int] = None
    headers: dict[str, str] = field(default_factory=dict)
    text: str = ""
    elapsed_ms: Optional[int] = None
    error: Optional[str] = None
    blocked_by_robots: bool = False
    blocked_reason: Optional[str] = None
    redirects: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.status is not None and 200 <= self.status < 300 and not self.error

    @property
    def content_type(self) -> str:
        return self.headers.get("content-type", "").lower()

    @property
    def is_html(self) -> bool:
        return "html" in self.content_type or (not self.content_type and "<html" in self.text[:2000].lower())


@dataclass
class RobotsInfo:
    found: bool
    status: Optional[int]
    parser: Optional[urllib.robotparser.RobotFileParser]
    disallow_all: bool = False
    sitemaps: list[str] = field(default_factory=list)
    crawl_delay: Optional[float] = None
    raw: str = ""

    def allows(self, url: str, agent: str) -> bool:
        if self.disallow_all:
            return False
        if self.parser is None:
            return True
        return self.parser.can_fetch(agent, url) and self.parser.can_fetch("BacklinkHunter", url)


CHALLENGE_MARKERS = (
    "cf-browser-verification",
    "challenge-platform",
    "just a moment...",
    "attention required! | cloudflare",
    "captcha",
    "are you a robot",
    "access denied",
)


def origin_of(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


class PoliteFetcher:
    def __init__(
        self,
        *,
        user_agent: Optional[str] = None,
        per_host_delay: Optional[float] = None,
        max_concurrency: Optional[int] = None,
        timeout: Optional[float] = None,
        max_bytes: Optional[int] = None,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        self.user_agent = user_agent or settings.user_agent
        self.per_host_delay = settings.per_host_delay if per_host_delay is None else per_host_delay
        self.timeout = timeout or settings.request_timeout
        self.max_bytes = max_bytes or settings.max_response_bytes
        self._sem = asyncio.Semaphore(max_concurrency or settings.max_concurrency)
        self._host_locks: dict[str, asyncio.Lock] = {}
        self._host_last: dict[str, float] = {}
        self._robots: dict[str, RobotsInfo] = {}
        self._robots_locks: dict[str, asyncio.Lock] = {}
        self.request_count = 0
        self._client = httpx.AsyncClient(
            headers={
                "User-Agent": self.user_agent,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.5",
                "Accept-Language": "en;q=0.9,*;q=0.5",
            },
            timeout=httpx.Timeout(self.timeout),
            follow_redirects=False,
            transport=transport,
            verify=True,
        )

    async def __aenter__(self) -> "PoliteFetcher":
        return self

    async def __aexit__(self, *exc) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    # ------------------------------------------------------------------ robots
    async def robots_for(self, url: str) -> RobotsInfo:
        origin = origin_of(url)
        lock = self._robots_locks.setdefault(origin, asyncio.Lock())
        async with lock:
            if origin in self._robots:
                return self._robots[origin]
            res = await self._raw_get(origin + "/robots.txt", max_redirects=3)
            info = self._parse_robots(res)
            self._robots[origin] = info
            return info

    def _parse_robots(self, res: FetchResult) -> RobotsInfo:
        if res.error or res.status is None:
            # Unreachable: be conservative, but only if the host itself errored.
            return RobotsInfo(found=False, status=None, parser=None, disallow_all=True)
        if res.status >= 500:
            return RobotsInfo(found=False, status=res.status, parser=None, disallow_all=True)
        if res.status >= 400 or "html" in res.content_type:
            # 4xx (or an HTML page served instead of robots.txt) = no restrictions.
            return RobotsInfo(found=False, status=res.status, parser=None)
        parser = urllib.robotparser.RobotFileParser()
        lines = res.text.splitlines()
        parser.parse(lines)
        sitemaps = [ln.split(":", 1)[1].strip() for ln in lines if ln.lower().startswith("sitemap:")]
        delay = None
        for agent in ("BacklinkHunter", "*"):
            try:
                d = parser.crawl_delay(agent)
            except Exception:  # pragma: no cover
                d = None
            if d:
                delay = float(d)
                break
        return RobotsInfo(
            found=True, status=res.status, parser=parser, sitemaps=sitemaps, crawl_delay=delay, raw=res.text[:20000]
        )

    # ------------------------------------------------------------------- fetch
    async def fetch(self, url: str, *, max_redirects: int = 5, check_robots: bool = True) -> FetchResult:
        """GET a URL politely. Never raises for network errors."""
        current = url
        redirects: list[str] = []
        for _ in range(max_redirects + 1):
            robots: Optional[RobotsInfo] = None
            if check_robots:
                robots = await self.robots_for(current)
                if not robots.allows(current, self.user_agent):
                    return FetchResult(
                        url=url,
                        final_url=current,
                        blocked_by_robots=True,
                        blocked_reason="Disallowed by robots.txt"
                        if not robots.disallow_all
                        else "robots.txt unreachable (treated as disallow)",
                        redirects=redirects,
                    )
            res = await self._raw_get(current, max_redirects=0, robots=robots)
            if res.status in (301, 302, 303, 307, 308) and "location" in res.headers:
                nxt = urljoin(current, res.headers["location"])
                redirects.append(nxt)
                current = nxt
                continue
            res.url = url
            res.redirects = redirects
            return res
        return FetchResult(url=url, final_url=current, error="Too many redirects", redirects=redirects)

    async def _wait_for_host(self, host: str, robots: Optional[RobotsInfo]) -> None:
        delay = self.per_host_delay
        if robots and robots.crawl_delay:
            delay = max(delay, min(robots.crawl_delay, 60.0))
        last = self._host_last.get(host)
        if last is not None:
            wait = last + delay - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)

    async def _raw_get(self, url: str, *, max_redirects: int = 0, robots: Optional[RobotsInfo] = None) -> FetchResult:
        host = urlsplit(url).netloc.lower()
        lock = self._host_locks.setdefault(host, asyncio.Lock())
        current = url
        redirects: list[str] = []
        async with lock:
            for _ in range(max_redirects + 1):
                await self._wait_for_host(host, robots)
                async with self._sem:
                    start = time.monotonic()
                    try:
                        result = await self._stream_get(current)
                    except httpx.HTTPError as exc:
                        result = FetchResult(url=url, final_url=current, error=f"{type(exc).__name__}: {exc}"[:500])
                    except Exception as exc:  # pragma: no cover - defensive
                        result = FetchResult(url=url, final_url=current, error=f"{type(exc).__name__}: {exc}"[:500])
                    finally:
                        self._host_last[host] = time.monotonic()
                        self.request_count += 1
                    result.elapsed_ms = int((time.monotonic() - start) * 1000)
                if (
                    max_redirects
                    and result.status in (301, 302, 303, 307, 308)
                    and "location" in result.headers
                    and urlsplit(urljoin(current, result.headers["location"])).netloc.lower() == host
                ):
                    current = urljoin(current, result.headers["location"])
                    redirects.append(current)
                    continue
                result.redirects = redirects
                self._mark_blocked(result)
                return result
        return FetchResult(url=url, final_url=current, error="Too many redirects")

    async def _stream_get(self, url: str) -> FetchResult:
        async with self._client.stream("GET", url) as resp:
            headers = {k.lower(): v for k, v in resp.headers.items()}
            ctype = headers.get("content-type", "").lower()
            body = b""
            if not ctype or any(t in ctype for t in TEXT_TYPES):
                async for chunk in resp.aiter_bytes():
                    body += chunk
                    if len(body) > self.max_bytes:
                        break
            encoding = resp.encoding or "utf-8"
            try:
                text = body.decode(encoding, errors="replace")
            except LookupError:
                text = body.decode("utf-8", errors="replace")
            return FetchResult(url=url, final_url=str(resp.url), status=resp.status_code, headers=headers, text=text)

    @staticmethod
    def _mark_blocked(result: FetchResult) -> None:
        if result.status in (401, 403, 429, 503):
            low = result.text[:5000].lower()
            if result.status in (401, 403):
                result.blocked_reason = f"Access restricted (HTTP {result.status})"
            elif result.status == 429:
                result.blocked_reason = "Rate limited by the website (HTTP 429)"
            if any(m in low for m in CHALLENGE_MARKERS):
                result.blocked_reason = "Bot challenge or CAPTCHA page (not bypassed)"

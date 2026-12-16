"""Public DNS and RDAP lookups (free, no keys)."""
from __future__ import annotations

import asyncio
import json
import socket
import time
from dataclasses import dataclass, field
from typing import Optional

import httpx

from app.config import settings
from app.scanner.domains import public_suffix, registrable_domain

IANA_RDAP_BOOTSTRAP = "https://data.iana.org/rdap/dns.json"
RDAP_FALLBACK = "https://rdap.org/domain/"
BOOTSTRAP_MAX_AGE = 7 * 24 * 3600


@dataclass
class DnsResult:
    resolves: bool
    addresses: list[str] = field(default_factory=list)
    error: Optional[str] = None


async def resolve_dns(host: str) -> DnsResult:
    loop = asyncio.get_running_loop()
    try:
        infos = await asyncio.wait_for(loop.getaddrinfo(host, 443, type=socket.SOCK_STREAM), timeout=10)
    except (socket.gaierror, OSError, asyncio.TimeoutError) as exc:
        return DnsResult(resolves=False, error=str(exc)[:200] or type(exc).__name__)
    addrs: list[str] = []
    for info in infos:
        ip = info[4][0]
        if ip not in addrs:
            addrs.append(ip)
    return DnsResult(resolves=bool(addrs), addresses=addrs[:8])


@dataclass
class RdapResult:
    status: str  # ok|not_supported|not_found|error
    registration_date: Optional[str] = None
    registrar: Optional[str] = None
    expiration_date: Optional[str] = None
    error: Optional[str] = None


class RdapClient:
    """Looks up the registry RDAP server via the IANA bootstrap file (cached on disk)."""

    _lock = asyncio.Lock()
    _last_request = 0.0

    def __init__(self, transport: Optional[httpx.AsyncBaseTransport] = None) -> None:
        self._transport = transport
        self._bootstrap: Optional[dict[str, str]] = None
        self.cache_file = settings.data_dir / "cache" / "rdap_dns.json"

    async def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            headers={"User-Agent": settings.user_agent, "Accept": "application/rdap+json, application/json"},
            timeout=httpx.Timeout(20),
            follow_redirects=True,
            transport=self._transport,
        )

    async def _load_bootstrap(self, client: httpx.AsyncClient) -> dict[str, str]:
        if self._bootstrap is not None:
            return self._bootstrap
        data = None
        if self.cache_file.exists() and time.time() - self.cache_file.stat().st_mtime < BOOTSTRAP_MAX_AGE:
            try:
                data = json.loads(self.cache_file.read_text(encoding="utf-8"))
            except ValueError:
                data = None
        if data is None:
            try:
                resp = await client.get(IANA_RDAP_BOOTSTRAP)
                resp.raise_for_status()
                data = resp.json()
                self.cache_file.parent.mkdir(parents=True, exist_ok=True)
                self.cache_file.write_text(json.dumps(data), encoding="utf-8")
            except (httpx.HTTPError, ValueError):
                data = {"services": []}
        mapping: dict[str, str] = {}
        for tlds, urls in data.get("services", []):
            https = [u for u in urls if u.startswith("https")] or urls
            if not https:
                continue
            for tld in tlds:
                mapping[tld.lower()] = https[0].rstrip("/") + "/"
        self._bootstrap = mapping
        return mapping

    async def lookup(self, host: str) -> RdapResult:
        domain = registrable_domain(host)
        tld = public_suffix(domain).split(".")[-1]
        async with self._client_ctx() as client:
            mapping = await self._load_bootstrap(client)
            base = mapping.get(tld)
            urls = [f"{base}domain/{domain}"] if base else []
            urls.append(RDAP_FALLBACK + domain)
            last_error = None
            for url in urls:
                async with RdapClient._lock:
                    wait = RdapClient._last_request + 1.0 - time.monotonic()
                    if wait > 0:
                        await asyncio.sleep(wait)
                    try:
                        resp = await client.get(url)
                    except httpx.HTTPError as exc:
                        last_error = f"{type(exc).__name__}"
                        continue
                    finally:
                        RdapClient._last_request = time.monotonic()
                if resp.status_code == 404:
                    if base and url.startswith(base):
                        return RdapResult(status="not_found")
                    continue
                if resp.status_code != 200:
                    last_error = f"HTTP {resp.status_code}"
                    continue
                try:
                    return parse_rdap(resp.json())
                except ValueError:
                    last_error = "Invalid RDAP response"
            if not base and last_error is None:
                return RdapResult(status="not_supported", error=f"No public RDAP service for .{tld}")
            return RdapResult(status="error" if last_error else "not_supported", error=last_error)

    def _client_ctx(self):
        return _AsyncClientCtx(self)


class _AsyncClientCtx:
    def __init__(self, owner: RdapClient) -> None:
        self.owner = owner
        self.client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self) -> httpx.AsyncClient:
        self.client = await self.owner._client()
        return self.client

    async def __aexit__(self, *exc) -> None:
        if self.client:
            await self.client.aclose()


def parse_rdap(data: dict) -> RdapResult:
    result = RdapResult(status="ok")
    for ev in data.get("events", []) or []:
        action = (ev.get("eventAction") or "").lower()
        date = ev.get("eventDate")
        if action == "registration" and date:
            result.registration_date = date[:10]
        elif action == "expiration" and date:
            result.expiration_date = date[:10]
    for ent in data.get("entities", []) or []:
        if "registrar" in [r.lower() for r in ent.get("roles", []) or []]:
            vcard = ent.get("vcardArray")
            if isinstance(vcard, list) and len(vcard) > 1:
                for item in vcard[1]:
                    if isinstance(item, list) and item and item[0] == "fn" and len(item) > 3:
                        result.registrar = str(item[3])[:255]
                        break
            if not result.registrar and ent.get("handle"):
                result.registrar = f"IANA ID {ent['handle']}"
            break
    return result

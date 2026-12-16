"""Domain normalisation helpers (offline; uses tldextract's bundled suffix list)."""
from __future__ import annotations

import re
from typing import Iterable, Optional
from urllib.parse import urlsplit

import tldextract

# suffix_list_urls=() keeps it offline: the bundled public suffix snapshot is used.
_extract = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)

_HOST_RE = re.compile(r"^(?=.{1,253}$)(?!-)[a-z0-9-]{1,63}(?<!-)(\.(?!-)[a-z0-9-]{1,63}(?<!-))+$")


def normalize_domain(value: str) -> Optional[str]:
    """Turn 'https://www.Example.com/path' into 'example.com'. Returns None if invalid."""
    if not value:
        return None
    raw = value.strip().strip("\"'").lower()
    if not raw or raw.startswith("#"):
        return None
    if "://" not in raw:
        raw = "http://" + raw
    try:
        host = urlsplit(raw).hostname or ""
    except ValueError:
        return None
    host = host.strip(".")
    if host.startswith("www."):
        host = host[4:]
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        return None
    if not _HOST_RE.match(host):
        return None
    ext = _extract(host)
    if not ext.suffix:
        return None
    return host


def registrable_domain(host: str) -> str:
    ext = _extract(host)
    if ext.domain and ext.suffix:
        return f"{ext.domain}.{ext.suffix}"
    return host


def public_suffix(host: str) -> str:
    return _extract(host).suffix


def same_site(host_a: str, host_b: str) -> bool:
    return registrable_domain(host_a.lower().removeprefix("www.")) == registrable_domain(
        host_b.lower().removeprefix("www.")
    )


def dedupe_domains(values: Iterable[str]) -> tuple[list[str], list[str]]:
    """Return (unique valid domains in input order, invalid inputs)."""
    seen: set[str] = set()
    out: list[str] = []
    invalid: list[str] = []
    for v in values:
        d = normalize_domain(v)
        if d is None:
            if v and v.strip():
                invalid.append(v.strip())
            continue
        if d not in seen:
            seen.add(d)
            out.append(d)
    return out, invalid

"""Backlink monitor: is my link still there, pointing to the right page, with the right rel?"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlsplit

from sqlalchemy import select

from app.crawler.fetcher import PoliteFetcher
from app.db.base import SessionLocal, utcnow
from app.db.models import Backlink, BacklinkCheck
from app.jobs.manager import Job
from app.scanner.html import parse_page


def _norm_url(u: str) -> str:
    p = urlsplit(u.strip())
    host = (p.hostname or "").lower().removeprefix("www.")
    path = p.path.rstrip("/") or ""
    q = f"?{p.query}" if p.query else ""
    return f"{host}{path}{q}"


def rel_kind(rel: list[str]) -> str:
    kinds = [k for k in ("sponsored", "ugc", "nofollow") if k in rel]
    return " ".join(kinds) if kinds else "dofollow"


@dataclass
class CheckResult:
    status: str  # active|missing|wrong_target|rel_changed|unreachable|blocked
    http_status: Optional[int]
    link_found: bool
    rel: Optional[str] = None
    anchor: Optional[str] = None
    href: Optional[str] = None
    content_hash: Optional[str] = None
    message: Optional[str] = None


async def check_link(fetcher: PoliteFetcher, source_url: str, target_url: str, expected_rel: str) -> CheckResult:
    res = await fetcher.fetch(source_url)
    if res.blocked_by_robots:
        return CheckResult("blocked", None, False, message=res.blocked_reason)
    if res.error or res.status is None:
        return CheckResult("unreachable", None, False, message=res.error)
    if res.blocked_reason:
        return CheckResult("blocked", res.status, False, message=res.blocked_reason)
    if res.status >= 400:
        return CheckResult("unreachable", res.status, False, message=f"Page returned HTTP {res.status}")
    page = parse_page(res.text, res.final_url)
    text = re.sub(r"\s+", " ", page.text).strip()
    content_hash = hashlib.sha256(text.encode("utf-8", "ignore")).hexdigest()

    target_norm = _norm_url(target_url)
    target_host = (urlsplit(target_url).hostname or "").lower().removeprefix("www.")
    exact = [l for l in page.external_links + page.internal_links if _norm_url(l.url) == target_norm]
    same_host = [
        l for l in page.external_links if (urlsplit(l.url).hostname or "").lower().removeprefix("www.") == target_host
    ]
    page_nofollow = bool(page.meta_robots and "nofollow" in page.meta_robots)

    if exact:
        link = exact[0]
        rel = rel_kind(link.rel)
        if page_nofollow and rel == "dofollow":
            rel = "nofollow"
        msg = "Page has meta robots nofollow" if page_nofollow else None
        expected = expected_rel.lower().strip() or "dofollow"
        ok = (rel == "dofollow") if expected == "dofollow" else expected in rel.split()
        return CheckResult("active" if ok else "rel_changed", res.status, True, rel, link.text, link.url, content_hash,
                           msg if ok else f"Expected {expected}, found {rel}")
    if same_host:
        link = same_host[0]
        return CheckResult("wrong_target", res.status, True, rel_kind(link.rel), link.text, link.url, content_hash,
                           f"Links to {link.url} instead of the target URL")
    return CheckResult("missing", res.status, False, content_hash=content_hash, message="Link not found on the page")


async def run_backlink_checks(job: Job, backlink_ids: Optional[list[int]] = None, fetcher: Optional[PoliteFetcher] = None) -> None:
    own = fetcher is None
    fetcher = fetcher or PoliteFetcher()
    try:
        with SessionLocal() as db:
            q = select(Backlink.id)
            if backlink_ids:
                q = q.where(Backlink.id.in_(backlink_ids))
            ids = list(db.scalars(q))
        job.total = len(ids)
        summary: dict[str, int] = {}
        for bid in ids:
            if job.cancelled:
                break
            with SessionLocal() as db:
                bl = db.get(Backlink, bid)
                if bl is None:
                    job.step()
                    continue
                src, tgt, exp = bl.source_url, bl.target_url, bl.expected_rel
            r = await check_link(fetcher, src, tgt, exp)
            with SessionLocal() as db:
                bl = db.get(Backlink, bid)
                changed = bool(bl.content_hash and r.content_hash and bl.content_hash != r.content_hash)
                db.add(
                    BacklinkCheck(
                        backlink_id=bid, status=r.status, http_status=r.http_status, link_found=r.link_found,
                        rel=r.rel, anchor=r.anchor, href=r.href, content_hash=r.content_hash,
                        page_changed=changed, message=r.message,
                    )
                )
                bl.status = r.status
                bl.last_http_status = r.http_status
                bl.last_checked_at = utcnow()
                if r.link_found:
                    bl.actual_rel, bl.actual_anchor, bl.actual_href = r.rel, r.anchor, r.href
                    bl.first_seen_at = bl.first_seen_at or utcnow()
                if r.content_hash:
                    if changed:
                        bl.page_changed_at = utcnow()
                    bl.content_hash = r.content_hash
                db.commit()
            summary[r.status] = summary.get(r.status, 0) + 1
            job.log(f"{src}: {r.status}{' - ' + r.message if r.message else ''}")
            job.step()
        job.result = summary
    finally:
        if own:
            await fetcher.aclose()

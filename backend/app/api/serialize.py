from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy.inspection import inspect

from app.db.models import (
    Backlink,
    BacklinkCheck,
    DiscoveredDomain,
    Note,
    Project,
    PublishingOpportunity,
    QualityScore,
    ScanHistory,
    ScanResult,
    TargetDomain,
)


def _iso(v: Any) -> Any:
    return v.isoformat() + "Z" if isinstance(v, datetime) else v


def columns(obj: Any, exclude: tuple[str, ...] = ()) -> dict[str, Any]:
    return {c.key: _iso(getattr(obj, c.key)) for c in inspect(obj).mapper.column_attrs if c.key not in exclude}


def project(p: Project) -> dict:
    d = columns(p)
    d["keyword_list"] = p.keyword_list
    return d


def target(t: TargetDomain) -> dict:
    return columns(t)


def domain(d: DiscoveredDomain) -> dict:
    return columns(d)


def scan(s: Optional[ScanResult]) -> Optional[dict]:
    return columns(s) if s else None


def quality(q: Optional[QualityScore]) -> Optional[dict]:
    if not q:
        return None
    d = columns(q)
    d["disclaimer"] = "Backlink Hunter's own score from public on-site signals. Not Moz DA/PA, Ahrefs DR or a Google metric."
    return d


def opportunity(o: PublishingOpportunity, with_domain: bool = False) -> dict:
    d = columns(o)
    if with_domain and o.domain is not None:
        d["domain"] = o.domain.domain
        d["domain_score"] = o.domain.latest_score
        d["domain_spam_risk"] = o.domain.latest_spam_risk
        d["project_id"] = o.domain.project_id
    return d


def history(h: ScanHistory) -> dict:
    return columns(h)


def note(n: Note) -> dict:
    return columns(n)


def backlink(b: Backlink) -> dict:
    return columns(b)


def backlink_check(c: BacklinkCheck) -> dict:
    return columns(c)

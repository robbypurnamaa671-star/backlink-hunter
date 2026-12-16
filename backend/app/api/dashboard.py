from __future__ import annotations

from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.base import get_db, utcnow
from app.db.models import Backlink, DiscoveredDomain, Project, PublishingOpportunity, ScanHistory
from app.discovery.sources import commoncrawl_pages, generate_queries
from app.scanner.domains import normalize_domain

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard")
def dashboard(project_id: Optional[int] = None, db: Session = Depends(get_db)):
    def dq(q):
        return q.where(DiscoveredDomain.project_id == project_id) if project_id else q

    total = db.scalar(dq(select(func.count(DiscoveredDomain.id))))
    analyzed = db.scalar(dq(select(func.count(DiscoveredDomain.id)).where(DiscoveredDomain.status == "scanned")))
    failed_scans = db.scalar(
        dq(select(func.count(DiscoveredDomain.id)).where(DiscoveredDomain.status.in_(["failed", "blocked"])))
    )
    qualified = db.scalar(
        dq(select(func.count(DiscoveredDomain.id)).where(
            DiscoveredDomain.latest_score >= 60, DiscoveredDomain.latest_spam_risk == "low"))
    )
    oq = select(func.count(PublishingOpportunity.id)).join(DiscoveredDomain).where(
        PublishingOpportunity.accepts_submissions == "yes"
    )
    publishing = db.scalar(dq(oq))
    bq = select(Backlink.status, func.count(Backlink.id)).group_by(Backlink.status)
    if project_id:
        bq = bq.where(Backlink.project_id == project_id)
    bl = dict(db.execute(bq).all())
    active = bl.get("active", 0)
    lost = sum(bl.get(k, 0) for k in ("missing", "wrong_target", "rel_changed", "unreachable"))

    by_type = dict(db.execute(dq(
        select(PublishingOpportunity.opportunity_type, func.count(PublishingOpportunity.id))
        .join(DiscoveredDomain).where(PublishingOpportunity.accepts_submissions != "no")
        .group_by(PublishingOpportunity.opportunity_type)
    )).all())
    by_category = db.execute(dq(
        select(DiscoveredDomain.category, func.count(DiscoveredDomain.id))
        .where(DiscoveredDomain.category.is_not(None)).group_by(DiscoveredDomain.category)
        .order_by(func.count(DiscoveredDomain.id).desc()).limit(8)
    )).all()
    buckets = {"0-19": 0, "20-39": 0, "40-59": 0, "60-79": 0, "80-100": 0}
    for (s,) in db.execute(dq(select(DiscoveredDomain.latest_score).where(DiscoveredDomain.latest_score.is_not(None)))):
        key = "80-100" if s >= 80 else f"{(s // 20) * 20}-{(s // 20) * 20 + 19}"
        buckets[key] += 1
    spam = dict(db.execute(dq(
        select(DiscoveredDomain.latest_spam_risk, func.count(DiscoveredDomain.id))
        .where(DiscoveredDomain.latest_spam_risk.is_not(None)).group_by(DiscoveredDomain.latest_spam_risk)
    )).all())
    pipeline = dict(db.execute(dq(
        select(DiscoveredDomain.opportunity_status, func.count(DiscoveredDomain.id))
        .group_by(DiscoveredDomain.opportunity_status)
    )).all())

    since = utcnow() - timedelta(days=13)
    hq = select(func.date(ScanHistory.started_at), func.count(ScanHistory.id)).where(
        ScanHistory.started_at >= since, ScanHistory.kind == "scan"
    ).group_by(func.date(ScanHistory.started_at))
    if project_id:
        hq = hq.join(DiscoveredDomain, ScanHistory.domain_id == DiscoveredDomain.id).where(
            DiscoveredDomain.project_id == project_id)
    per_day = dict(db.execute(hq).all())
    days = [(since + timedelta(days=i)).date().isoformat() for i in range(14)]
    activity = [{"date": d, "scans": per_day.get(d, 0)} for d in days]

    top = db.scalars(dq(
        select(DiscoveredDomain).where(DiscoveredDomain.opportunity_count > 0, DiscoveredDomain.latest_spam_risk != "high")
        .order_by(DiscoveredDomain.latest_score.desc().nulls_last()).limit(8)
    )).all()

    return {
        "totals": {
            "discovered": total,
            "analyzed": analyzed,
            "failed_scans": failed_scans,
            "qualified": qualified,
            "publishing_opportunities": publishing,
            "active_backlinks": active,
            "lost_backlinks": lost,
            "backlinks_total": sum(bl.values()),
        },
        "backlink_status": bl,
        "opportunities_by_type": by_type,
        "domains_by_category": [{"category": c, "count": n} for c, n in by_category],
        "score_distribution": [{"bucket": k, "count": v} for k, v in buckets.items()],
        "spam_risk": spam,
        "pipeline": pipeline,
        "scan_activity": activity,
        "top_domains": [
            {"id": d.id, "domain": d.domain, "score": d.latest_score, "spam_risk": d.latest_spam_risk,
             "opportunities": d.opportunity_count, "category": d.category}
            for d in top
        ],
        "projects": db.scalar(select(func.count(Project.id))),
    }


class QueryRequest(BaseModel):
    keywords: list[str] = []
    niche: Optional[str] = None
    language: Optional[str] = None
    types: Optional[list[str]] = None
    project_id: Optional[int] = None


@router.post("/discovery/queries")
def discovery_queries(body: QueryRequest, db: Session = Depends(get_db)):
    keywords, niche, lang = list(body.keywords), body.niche, body.language
    if body.project_id and not keywords:
        p = db.get(Project, body.project_id)
        if p:
            keywords, niche, lang = p.keyword_list, niche or p.niche, lang or p.language
    return {
        "queries": generate_queries(keywords, niche, lang, body.types),
        "note": "Open these in your own browser. Backlink Hunter does not scrape search engines. "
                "Paste the sites you find into Add domains, or export results and import a CSV.",
    }


@router.get("/discovery/commoncrawl")
async def discovery_commoncrawl(domain: str, limit: int = 50):
    d = normalize_domain(domain)
    if not d:
        return {"ok": False, "error": "Invalid domain", "urls": []}
    return await commoncrawl_pages(d, min(max(limit, 1), 200))

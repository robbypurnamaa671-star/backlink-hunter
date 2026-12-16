from __future__ import annotations

import csv
import io
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import asc, desc, func, select
from sqlalchemy.orm import Session, joinedload

from app.api import serialize as S
from app.db.base import get_db
from app.db.models import DiscoveredDomain, PublishingOpportunity

router = APIRouter(prefix="/api/opportunities", tags=["opportunities"])

STATUSES = {"new", "saved", "contacted", "submitted", "published", "rejected", "ignored"}
TYPES = {"guest_post", "editorial", "resource_page", "directory", "community", "partnership", "unknown"}
SORT = {
    "confidence": PublishingOpportunity.confidence,
    "detected": PublishingOpportunity.detected_at,
    "type": PublishingOpportunity.opportunity_type,
    "status": PublishingOpportunity.status,
    "score": DiscoveredDomain.latest_score,
    "domain": DiscoveredDomain.domain,
}


class OpportunityPatch(BaseModel):
    status: Optional[str] = None
    opportunity_type: Optional[str] = None
    contact_email: Optional[str] = None


def _q(q, project_id, type, accepts, status, verified, min_confidence, search, include_paid):
    q = q.join(DiscoveredDomain, PublishingOpportunity.domain_id == DiscoveredDomain.id)
    if project_id:
        q = q.where(DiscoveredDomain.project_id == project_id)
    if type:
        q = q.where(PublishingOpportunity.opportunity_type.in_(type.split(",")))
    if accepts:
        q = q.where(PublishingOpportunity.accepts_submissions.in_(accepts.split(",")))
    if status:
        q = q.where(PublishingOpportunity.status.in_(status.split(",")))
    if verified is not None:
        q = q.where(PublishingOpportunity.verified == verified)
    if min_confidence is not None:
        q = q.where(PublishingOpportunity.confidence >= min_confidence)
    if search:
        like = f"%{search.lower()}%"
        q = q.where(DiscoveredDomain.domain.like(like) | PublishingOpportunity.url.like(like))
    if not include_paid:
        q = q.where(PublishingOpportunity.paid_only.is_(False))
    return q


@router.get("")
def list_opportunities(
    project_id: Optional[int] = None,
    type: Optional[str] = None,
    accepts: Optional[str] = "yes,unclear",
    status: Optional[str] = None,
    verified: Optional[bool] = None,
    min_confidence: Optional[float] = None,
    search: Optional[str] = None,
    include_paid: bool = True,
    sort: str = "confidence",
    order: str = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
):
    args = (project_id, type, accepts, status, verified, min_confidence, search, include_paid)
    total = db.scalar(_q(select(func.count(PublishingOpportunity.id)), *args))
    q = _q(select(PublishingOpportunity).options(joinedload(PublishingOpportunity.domain)), *args)
    col = SORT.get(sort, PublishingOpportunity.confidence)
    q = q.order_by((desc if order == "desc" else asc)(col).nulls_last(), PublishingOpportunity.id.desc())
    rows = db.scalars(q.offset((page - 1) * page_size).limit(page_size)).unique().all()
    return {"total": total, "page": page, "page_size": page_size,
            "items": [S.opportunity(o, with_domain=True) for o in rows]}


@router.get("/export.csv")
def export_opportunities(
    project_id: Optional[int] = None,
    type: Optional[str] = None,
    accepts: Optional[str] = "yes,unclear",
    status: Optional[str] = None,
    verified: Optional[bool] = None,
    min_confidence: Optional[float] = None,
    search: Optional[str] = None,
    include_paid: bool = True,
    db: Session = Depends(get_db),
):
    args = (project_id, type, accepts, status, verified, min_confidence, search, include_paid)
    rows = db.scalars(
        _q(select(PublishingOpportunity).options(joinedload(PublishingOpportunity.domain)), *args)
        .order_by(PublishingOpportunity.confidence.desc())
    ).unique().all()
    buf = io.StringIO()
    buf.write("﻿")
    w = csv.writer(buf)
    w.writerow(["domain", "url", "type", "accepts_submissions", "verified", "confidence", "paid_placement",
                "status", "contact_email", "requirements", "evidence", "bh_quality_score", "spam_risk", "detected_at"])
    for o in rows:
        w.writerow([
            o.domain.domain, o.url, o.opportunity_type, o.accepts_submissions, "yes" if o.verified else "no",
            o.confidence, "yes" if o.paid_only else "no", o.status, o.contact_email or "",
            " | ".join(o.requirements or []), " | ".join(o.evidence or []),
            o.domain.latest_score if o.domain.latest_score is not None else "unavailable",
            o.domain.latest_spam_risk or "unavailable", o.detected_at.isoformat(),
        ])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=backlink-hunter-opportunities.csv"})


@router.patch("/{opp_id}")
def update_opportunity(opp_id: int, body: OpportunityPatch, db: Session = Depends(get_db)):
    o = db.get(PublishingOpportunity, opp_id)
    if not o:
        raise HTTPException(404, "Opportunity not found")
    data = body.model_dump(exclude_unset=True)
    if "status" in data and data["status"] not in STATUSES:
        raise HTTPException(422, f"Status must be one of {sorted(STATUSES)}")
    if "opportunity_type" in data and data["opportunity_type"] not in TYPES:
        raise HTTPException(422, "Invalid type")
    for k, v in data.items():
        setattr(o, k, v)
    if data.get("status") == "saved":
        o.domain.saved = True
    db.commit()
    return S.opportunity(o, with_domain=True)

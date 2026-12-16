from __future__ import annotations

import csv
import io
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session

from app.api import serialize as S
from app.api.projects import get_project
from app.db.base import get_db
from app.db.models import DiscoveredDomain, Note, PublishingOpportunity, ScanHistory
from app.discovery.sources import parse_import
from app.scanner.domains import dedupe_domains

router = APIRouter(prefix="/api", tags=["domains"])

SORTABLE = {
    "domain": DiscoveredDomain.domain,
    "score": DiscoveredDomain.latest_score,
    "spam": DiscoveredDomain.latest_spam_risk,
    "status": DiscoveredDomain.status,
    "category": DiscoveredDomain.category,
    "opportunities": DiscoveredDomain.opportunity_count,
    "scanned": DiscoveredDomain.last_scanned_at,
    "created": DiscoveredDomain.created_at,
    "opportunity_status": DiscoveredDomain.opportunity_status,
}
OPP_STATUSES = {"none", "prospect", "contacted", "negotiating", "accepted", "published", "rejected", "not_suitable"}


class DomainsIn(BaseModel):
    project_id: int
    domains: str  # newline/comma separated domains or URLs
    source: str = "manual"
    category: Optional[str] = None


class DomainPatch(BaseModel):
    category: Optional[str] = None
    niche: Optional[str] = None
    saved: Optional[bool] = None
    opportunity_status: Optional[str] = None
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None
    contact_url: Optional[str] = None
    publishing_requirements: Optional[str] = None


class BulkIds(BaseModel):
    ids: list[int]


class BulkPatch(BaseModel):
    ids: list[int]
    patch: DomainPatch


class NoteIn(BaseModel):
    body: str
    domain_id: Optional[int] = None
    opportunity_id: Optional[int] = None
    backlink_id: Optional[int] = None


def _add_domains(db: Session, project_id: int, domains: list[str], source: str, category: Optional[str]) -> dict:
    existing = set(
        db.scalars(
            select(DiscoveredDomain.domain).where(
                DiscoveredDomain.project_id == project_id, DiscoveredDomain.domain.in_(domains)
            )
        )
    )
    added = []
    for d in domains:
        if d in existing:
            continue
        db.add(DiscoveredDomain(project_id=project_id, domain=d, source=source, category=category))
        added.append(d)
    db.commit()
    return {"added": len(added), "duplicates": len(domains) - len(added), "added_domains": added[:500]}


def _filtered(
    q, project_id, search, status, category, saved, opportunity_status, spam_risk, min_score, has_opportunities
):
    if project_id:
        q = q.where(DiscoveredDomain.project_id == project_id)
    if search:
        like = f"%{search.lower()}%"
        q = q.where(or_(DiscoveredDomain.domain.like(like), DiscoveredDomain.category.ilike(like)))
    if status:
        q = q.where(DiscoveredDomain.status.in_(status.split(",")))
    if category:
        q = q.where(DiscoveredDomain.category == category)
    if saved is not None:
        q = q.where(DiscoveredDomain.saved == saved)
    if opportunity_status:
        q = q.where(DiscoveredDomain.opportunity_status.in_(opportunity_status.split(",")))
    if spam_risk:
        q = q.where(DiscoveredDomain.latest_spam_risk.in_(spam_risk.split(",")))
    if min_score is not None:
        q = q.where(DiscoveredDomain.latest_score >= min_score)
    if has_opportunities:
        q = q.where(DiscoveredDomain.opportunity_count > 0)
    return q


@router.get("/domains")
def list_domains(
    project_id: Optional[int] = None,
    search: Optional[str] = None,
    status: Optional[str] = None,
    category: Optional[str] = None,
    saved: Optional[bool] = None,
    opportunity_status: Optional[str] = None,
    spam_risk: Optional[str] = None,
    min_score: Optional[int] = None,
    has_opportunities: bool = False,
    sort: str = "created",
    order: str = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
):
    args = (project_id, search, status, category, saved, opportunity_status, spam_risk, min_score, has_opportunities)
    q = _filtered(select(DiscoveredDomain), *args)
    total = db.scalar(_filtered(select(func.count(DiscoveredDomain.id)), *args))
    col = SORTABLE.get(sort, DiscoveredDomain.created_at)
    direction = desc if order == "desc" else asc
    q = q.order_by(direction(col).nulls_last(), DiscoveredDomain.id.desc())
    rows = db.scalars(q.offset((page - 1) * page_size).limit(page_size)).all()
    categories = sorted(
        c for c in db.scalars(select(DiscoveredDomain.category).distinct()) if c
    )
    return {"total": total, "page": page, "page_size": page_size, "items": [S.domain(d) for d in rows],
            "categories": categories}


@router.post("/domains", status_code=201)
def add_domains(body: DomainsIn, db: Session = Depends(get_db)):
    get_project(db, body.project_id)
    raw = body.domains.replace(",", "\n").splitlines()
    unique, invalid = dedupe_domains(raw)
    if not unique:
        raise HTTPException(422, "No valid domains found")
    res = _add_domains(db, body.project_id, unique, body.source, body.category)
    res["invalid"] = invalid[:100]
    return res


@router.post("/domains/import", status_code=201)
async def import_domains(
    project_id: int = Form(...),
    file: UploadFile = File(...),
    category: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    get_project(db, project_id)
    content = await file.read()
    if len(content) > 20_000_000:
        raise HTTPException(413, "File too large (max 20 MB)")
    unique, invalid = parse_import(content, file.filename or "")
    if not unique:
        raise HTTPException(422, "No valid domains found in the file")
    res = _add_domains(db, project_id, unique, "import", category)
    res["invalid"] = invalid[:100]
    res["invalid_count"] = len(invalid)
    return res


@router.get("/domains/export.csv")
def export_domains(
    project_id: Optional[int] = None,
    search: Optional[str] = None,
    status: Optional[str] = None,
    category: Optional[str] = None,
    saved: Optional[bool] = None,
    opportunity_status: Optional[str] = None,
    spam_risk: Optional[str] = None,
    min_score: Optional[int] = None,
    has_opportunities: bool = False,
    db: Session = Depends(get_db),
):
    args = (project_id, search, status, category, saved, opportunity_status, spam_risk, min_score, has_opportunities)
    rows = db.scalars(_filtered(select(DiscoveredDomain), *args).order_by(DiscoveredDomain.domain)).all()
    buf = io.StringIO()
    buf.write("﻿")  # Excel-friendly UTF-8
    w = csv.writer(buf)
    w.writerow([
        "domain", "status", "category", "bh_quality_score", "spam_risk", "opportunity_count", "opportunity_status",
        "saved", "contact_name", "contact_email", "contact_url", "publishing_requirements", "title", "language",
        "country", "https", "registration_date", "last_scanned_at", "notes",
    ])
    for d in rows:
        s = d.scans[0] if d.scans else None
        w.writerow([
            d.domain, d.status, d.category or "", d.latest_score if d.latest_score is not None else "unavailable",
            d.latest_spam_risk or "unavailable", d.opportunity_count, d.opportunity_status, "yes" if d.saved else "no",
            d.contact_name or "", d.contact_email or "", d.contact_url or "", d.publishing_requirements or "",
            (s.title if s else "") or "", (s.language if s else None) or "unavailable",
            (s.country if s else None) or "unavailable",
            "" if not s or s.https_available is None else ("yes" if s.https_available else "no"),
            (s.registration_date if s else None) or "unavailable",
            d.last_scanned_at.isoformat() if d.last_scanned_at else "",
            " | ".join(n.body.replace("\n", " ") for n in d.notes),
        ])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=backlink-hunter-domains.csv"})


@router.get("/domains/{domain_id}")
def read_domain(domain_id: int, db: Session = Depends(get_db)):
    d = db.get(DiscoveredDomain, domain_id)
    if not d:
        raise HTTPException(404, "Domain not found")
    out = S.domain(d)
    out["latest_scan"] = S.scan(d.scans[0] if d.scans else None)
    out["quality"] = S.quality(d.quality_scores[0] if d.quality_scores else None)
    out["opportunities"] = [S.opportunity(o) for o in sorted(d.opportunities, key=lambda o: -o.confidence)]
    out["notes"] = [S.note(n) for n in sorted(d.notes, key=lambda n: n.created_at, reverse=True)]
    hist = db.scalars(
        select(ScanHistory).where(ScanHistory.domain_id == domain_id).order_by(ScanHistory.id.desc()).limit(20)
    )
    out["history"] = [S.history(h) for h in hist]
    out["score_history"] = [
        {"score": q.score, "spam_risk": q.spam_risk, "computed_at": S._iso(q.computed_at)} for q in d.quality_scores[:20]
    ]
    return out


@router.patch("/domains/{domain_id}")
def update_domain(domain_id: int, body: DomainPatch, db: Session = Depends(get_db)):
    d = db.get(DiscoveredDomain, domain_id)
    if not d:
        raise HTTPException(404, "Domain not found")
    data = body.model_dump(exclude_unset=True)
    if "opportunity_status" in data and data["opportunity_status"] not in OPP_STATUSES:
        raise HTTPException(422, f"Status must be one of {sorted(OPP_STATUSES)}")
    for k, v in data.items():
        setattr(d, k, v)
    db.commit()
    return S.domain(d)


@router.post("/domains/bulk-update")
def bulk_update(body: BulkPatch, db: Session = Depends(get_db)):
    data = body.patch.model_dump(exclude_unset=True)
    if "opportunity_status" in data and data["opportunity_status"] not in OPP_STATUSES:
        raise HTTPException(422, "Invalid status")
    n = 0
    for d in db.scalars(select(DiscoveredDomain).where(DiscoveredDomain.id.in_(body.ids))):
        for k, v in data.items():
            setattr(d, k, v)
        n += 1
    db.commit()
    return {"updated": n}


@router.post("/domains/bulk-delete")
def bulk_delete(body: BulkIds, db: Session = Depends(get_db)):
    n = 0
    for d in db.scalars(select(DiscoveredDomain).where(DiscoveredDomain.id.in_(body.ids))):
        db.delete(d)
        n += 1
    db.commit()
    return {"deleted": n}


@router.delete("/domains/{domain_id}", status_code=204)
def delete_domain(domain_id: int, db: Session = Depends(get_db)):
    d = db.get(DiscoveredDomain, domain_id)
    if not d:
        raise HTTPException(404, "Domain not found")
    db.delete(d)
    db.commit()


# ------------------------------------------------------------------ notes
@router.post("/notes", status_code=201)
def add_note(body: NoteIn, db: Session = Depends(get_db)):
    if not body.body.strip():
        raise HTTPException(422, "Note is empty")
    if not (body.domain_id or body.opportunity_id or body.backlink_id):
        raise HTTPException(422, "A note must belong to a domain, opportunity or backlink")
    if body.opportunity_id and not body.domain_id:
        o = db.get(PublishingOpportunity, body.opportunity_id)
        body.domain_id = o.domain_id if o else None
    n = Note(**body.model_dump())
    db.add(n)
    db.commit()
    return S.note(n)


@router.delete("/notes/{note_id}", status_code=204)
def delete_note(note_id: int, db: Session = Depends(get_db)):
    n = db.get(Note, note_id)
    if not n:
        raise HTTPException(404, "Note not found")
    db.delete(n)
    db.commit()

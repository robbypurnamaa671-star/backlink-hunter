from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import serialize as S
from app.api.projects import get_project
from app.db.base import get_db
from app.db.models import Backlink, BacklinkCheck, TargetDomain
from app.jobs.manager import jobs
from app.monitor.checker import run_backlink_checks
from app.scanner.domains import normalize_domain

router = APIRouter(prefix="/api/backlinks", tags=["backlinks"])
RELS = {"dofollow", "nofollow", "sponsored", "ugc"}


class BacklinkIn(BaseModel):
    project_id: int
    source_url: str
    target_url: str
    anchor_text: Optional[str] = None
    expected_rel: str = "dofollow"
    target_domain: Optional[str] = None  # your website; created as a target if new


class BacklinkPatch(BaseModel):
    source_url: Optional[str] = None
    target_url: Optional[str] = None
    anchor_text: Optional[str] = None
    expected_rel: Optional[str] = None


class CheckRequest(BaseModel):
    ids: Optional[list[int]] = None


def _valid_url(u: str) -> bool:
    return u.startswith(("http://", "https://")) and normalize_domain(u) is not None


@router.get("")
def list_backlinks(project_id: Optional[int] = None, status: Optional[str] = None, db: Session = Depends(get_db)):
    q = select(Backlink)
    if project_id:
        q = q.where(Backlink.project_id == project_id)
    if status:
        q = q.where(Backlink.status.in_(status.split(",")))
    rows = db.scalars(q.order_by(Backlink.id.desc())).all()
    targets = {t.id: t.domain for t in db.scalars(select(TargetDomain))}
    out = []
    for b in rows:
        d = S.backlink(b)
        d["target_domain"] = targets.get(b.target_domain_id)
        out.append(d)
    return out


@router.post("", status_code=201)
def create_backlink(body: BacklinkIn, db: Session = Depends(get_db)):
    get_project(db, body.project_id)
    if not _valid_url(body.source_url) or not _valid_url(body.target_url):
        raise HTTPException(422, "Backlink URL and target URL must be full http(s) URLs")
    if body.expected_rel not in RELS:
        raise HTTPException(422, f"Expected attribute must be one of {sorted(RELS)}")
    tdom = normalize_domain(body.target_domain or body.target_url)
    target = db.scalar(select(TargetDomain).where(TargetDomain.project_id == body.project_id, TargetDomain.domain == tdom))
    if target is None and tdom:
        target = TargetDomain(project_id=body.project_id, domain=tdom)
        db.add(target)
        db.flush()
    b = Backlink(
        project_id=body.project_id, target_domain_id=target.id if target else None, source_url=body.source_url.strip(),
        target_url=body.target_url.strip(), anchor_text=body.anchor_text, expected_rel=body.expected_rel,
    )
    db.add(b)
    db.commit()
    return S.backlink(b)


@router.get("/{backlink_id}")
def read_backlink(backlink_id: int, db: Session = Depends(get_db)):
    b = db.get(Backlink, backlink_id)
    if not b:
        raise HTTPException(404, "Backlink not found")
    d = S.backlink(b)
    d["checks"] = [S.backlink_check(c) for c in b.checks[:50]]
    d["notes"] = [S.note(n) for n in b.notes]
    return d


@router.patch("/{backlink_id}")
def update_backlink(backlink_id: int, body: BacklinkPatch, db: Session = Depends(get_db)):
    b = db.get(Backlink, backlink_id)
    if not b:
        raise HTTPException(404, "Backlink not found")
    data = body.model_dump(exclude_unset=True)
    if "expected_rel" in data and data["expected_rel"] not in RELS:
        raise HTTPException(422, "Invalid attribute")
    for k in ("source_url", "target_url"):
        if k in data and not _valid_url(data[k]):
            raise HTTPException(422, f"Invalid {k}")
    for k, v in data.items():
        setattr(b, k, v)
    db.commit()
    return S.backlink(b)


@router.delete("/{backlink_id}", status_code=204)
def delete_backlink(backlink_id: int, db: Session = Depends(get_db)):
    b = db.get(Backlink, backlink_id)
    if not b:
        raise HTTPException(404, "Backlink not found")
    db.delete(b)
    db.commit()


@router.post("/check", status_code=202)
async def check_backlinks(body: CheckRequest):
    if jobs.active("monitor"):
        raise HTTPException(409, "A backlink check is already running")
    n = len(body.ids) if body.ids else None
    job = jobs.start("monitor", f"Check {n} backlink(s)" if n else "Check all backlinks",
                     lambda j: run_backlink_checks(j, body.ids))
    return job.as_dict()

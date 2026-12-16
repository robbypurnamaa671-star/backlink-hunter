from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import APP_VERSION, settings
from app.crawler.render import playwright_available
from app.db.base import get_db
from app.db.models import DiscoveredDomain
from app.jobs.manager import jobs
from app.providers.base import available_providers
from app.scanner.service import bulk_unlocked, run_scan_job, set_bulk_unlocked

router = APIRouter(prefix="/api", tags=["scans"])


class ScanRequest(BaseModel):
    domain_ids: Optional[list[int]] = None
    project_id: Optional[int] = None
    only_unscanned: bool = True
    rdap: bool = True


class SettingsPatch(BaseModel):
    bulk_scan_unlocked: Optional[bool] = None


@router.post("/scans", status_code=202)
async def start_scan(body: ScanRequest, db: Session = Depends(get_db)):
    if body.domain_ids:
        ids = list(db.scalars(select(DiscoveredDomain.id).where(DiscoveredDomain.id.in_(body.domain_ids))))
    elif body.project_id:
        q = select(DiscoveredDomain.id).where(DiscoveredDomain.project_id == body.project_id)
        if body.only_unscanned:
            q = q.where(DiscoveredDomain.status.in_(["new", "failed"]))
        ids = list(db.scalars(q.order_by(DiscoveredDomain.id)))
    else:
        raise HTTPException(422, "Give domain_ids or project_id")
    if not ids:
        raise HTTPException(422, "No domains to scan")
    busy = {d for d in db.scalars(select(DiscoveredDomain.id).where(
        DiscoveredDomain.id.in_(ids), DiscoveredDomain.status.in_(["queued", "scanning"])))}
    ids = [i for i in ids if i not in busy]
    if not ids:
        raise HTTPException(409, "These domains are already being scanned")

    unlocked = bulk_unlocked(db)
    limit = settings.small_batch_limit
    if not unlocked and len(ids) > limit:
        raise HTTPException(
            403,
            f"Bulk scanning is locked until a small test batch (up to {limit} domains) succeeds. "
            f"Select {limit} or fewer domains first.",
        )
    kind = "scan" if unlocked else "scan_test"
    label = f"Scan {len(ids)} domain{'s' if len(ids) != 1 else ''}" + ("" if unlocked else " (test batch)")
    job = jobs.start(kind, label, lambda j: run_scan_job(j, ids, do_rdap=body.rdap))
    return job.as_dict()


@router.get("/jobs")
def list_jobs():
    return [j.as_dict() for j in jobs.list()]


@router.get("/jobs/{job_id}")
def get_job(job_id: str):
    j = jobs.get(job_id)
    if not j:
        raise HTTPException(404, "Job not found")
    return j.as_dict()


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str):
    if not jobs.cancel(job_id):
        raise HTTPException(409, "Job is not running")
    return {"ok": True}


@router.get("/settings")
def get_settings(db: Session = Depends(get_db)):
    return {
        "version": APP_VERSION,
        "bulk_scan_unlocked": bulk_unlocked(db),
        "small_batch_limit": settings.small_batch_limit,
        "user_agent": settings.user_agent,
        "per_host_delay": settings.per_host_delay,
        "max_concurrency": settings.max_concurrency,
        "max_pages_per_domain": settings.max_pages_per_domain,
        "request_timeout": settings.request_timeout,
        "use_playwright": settings.use_playwright,
        "playwright_installed": playwright_available(),
        "monitor_hour": settings.monitor_hour,
        "database": str(settings.db_path),
        "providers": available_providers(),
    }


@router.patch("/settings")
def patch_settings(body: SettingsPatch, db: Session = Depends(get_db)):
    if body.bulk_scan_unlocked is not None:
        set_bulk_unlocked(db, body.bulk_scan_unlocked)
    return get_settings(db)

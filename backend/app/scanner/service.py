"""Persist scan outcomes and run scan batches as background jobs."""
from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.crawler.fetcher import PoliteFetcher
from app.db.base import SessionLocal, utcnow
from app.db.models import (
    AppSetting,
    DiscoveredDomain,
    PublishingOpportunity,
    QualityScore,
    ScanHistory,
    ScanResult,
)
from app.jobs.manager import Job, jobs
from app.quality.score import compute_quality
from app.scanner.lookups import RdapClient
from app.scanner.pipeline import ScanOutcome, scan_domain

SCAN_FIELDS = {c.name for c in ScanResult.__table__.columns} - {"id", "domain_id", "scanned_at"}

BULK_UNLOCK_KEY = "bulk_scan_unlocked"


def bulk_unlocked(db: Session) -> bool:
    row = db.get(AppSetting, BULK_UNLOCK_KEY)
    return bool(row and row.value == "1")


def set_bulk_unlocked(db: Session, value: bool) -> None:
    row = db.get(AppSetting, BULK_UNLOCK_KEY)
    if row is None:
        db.add(AppSetting(key=BULK_UNLOCK_KEY, value="1" if value else "0"))
    else:
        row.value = "1" if value else "0"
    db.commit()


def save_outcome(db: Session, domain: DiscoveredDomain, outcome: ScanOutcome, job_id: Optional[str] = None) -> ScanResult:
    fields = {k: v for k, v in outcome.fields.items() if k in SCAN_FIELDS}
    scan = ScanResult(domain_id=domain.id, pages_fetched=outcome.pages_fetched, **fields)
    db.add(scan)
    db.flush()

    if outcome.status == "scanned":
        for v in outcome.opportunities:
            existing = db.scalar(
                select(PublishingOpportunity).where(
                    PublishingOpportunity.domain_id == domain.id, PublishingOpportunity.url == v.url
                )
            )
            data = dict(
                scan_id=scan.id,
                page_title=v.title,
                opportunity_type=v.opportunity_type,
                accepts_submissions=v.accepts_submissions,
                confidence=v.confidence,
                verified=v.verified,
                paid_only=v.paid_only,
                evidence=v.evidence,
                requirements=v.requirements,
                contact_email=v.contact_email,
            )
            if existing:
                for k, val in data.items():
                    setattr(existing, k, val)
            else:
                db.add(PublishingOpportunity(domain_id=domain.id, url=v.url, **data))

        project = domain.project
        q = compute_quality(outcome.fields, project.keyword_list if project else None, project.niche if project else None)
        db.add(
            QualityScore(
                domain_id=domain.id,
                scan_id=scan.id,
                score=q.score,
                spam_score=q.spam_score,
                spam_risk=q.spam_risk,
                factors=q.factors,
                spam_flags=q.spam_flags,
                unavailable=q.unavailable,
                model_version=q.model_version,
            )
        )
        domain.latest_score = q.score
        domain.latest_spam_risk = q.spam_risk
        if not domain.category and outcome.fields.get("category"):
            domain.category = outcome.fields["category"]
        if not domain.contact_email and outcome.fields.get("contact_emails"):
            best = next((v.contact_email for v in outcome.opportunities if v.contact_email), None)
            domain.contact_email = best or outcome.fields["contact_emails"][0]

    db.flush()
    domain.opportunity_count = len(
        db.scalars(
            select(PublishingOpportunity.id).where(
                PublishingOpportunity.domain_id == domain.id, PublishingOpportunity.accepts_submissions != "no"
            )
        ).all()
    )
    domain.status = outcome.status
    domain.last_scanned_at = utcnow()
    db.add(
        ScanHistory(
            domain_id=domain.id,
            job_id=job_id,
            kind="scan",
            status={"scanned": "ok"}.get(outcome.status, outcome.status),
            message=outcome.message,
            pages_fetched=outcome.pages_fetched,
            duration_ms=outcome.duration_ms,
            finished_at=utcnow(),
        )
    )
    db.commit()
    return scan


async def run_scan_job(job: Job, domain_ids: list[int], do_rdap: bool = True, fetcher: Optional[PoliteFetcher] = None) -> None:
    import asyncio

    own_fetcher = fetcher is None
    fetcher = fetcher or PoliteFetcher()
    rdap = RdapClient()
    job.total = len(domain_ids)
    ok = 0
    try:
        with SessionLocal() as db:
            for did in domain_ids:
                d = db.get(DiscoveredDomain, did)
                if d:
                    d.status = "queued"
            db.commit()

        sem = asyncio.Semaphore(2)  # two domains at a time; per-host delays still apply

        async def one(did: int) -> None:
            nonlocal ok
            if job.cancelled:
                return
            async with sem:
                if job.cancelled:
                    return
                with SessionLocal() as db:
                    domain = db.get(DiscoveredDomain, did)
                    if domain is None:
                        job.step()
                        return
                    domain.status = "scanning"
                    db.commit()
                    name = domain.domain
                    keywords = domain.project.keyword_list if domain.project else []
                job.log(f"Scanning {name}")
                try:
                    outcome = await scan_domain(name, fetcher, rdap=rdap, keywords=keywords, do_rdap=do_rdap)
                except Exception as exc:  # keep the batch going
                    outcome = ScanOutcome(domain=name, status="failed", message=f"Scanner error: {exc}"[:500])
                    outcome.fields["error"] = outcome.message
                with SessionLocal() as db:
                    domain = db.get(DiscoveredDomain, did)
                    if domain is not None:
                        save_outcome(db, domain, outcome, job.id)
                if outcome.status == "scanned":
                    ok += 1
                job.log(f"{name}: {outcome.status} - {outcome.message or ''}")
                job.step()

        await asyncio.gather(*(one(d) for d in domain_ids))
        if job.cancelled:
            with SessionLocal() as db:
                for did in domain_ids:
                    d = db.get(DiscoveredDomain, did)
                    if d and d.status in ("queued", "scanning"):
                        d.status = "new"
                db.commit()
        job.result = {"scanned": ok, "total": len(domain_ids)}
        # A successful small batch unlocks bulk scanning.
        if ok > 0 and job.kind == "scan_test":
            with SessionLocal() as db:
                set_bulk_unlocked(db, True)
            job.log("Small-batch test succeeded: bulk scanning is now enabled")
    finally:
        if own_fetcher:
            await fetcher.aclose()

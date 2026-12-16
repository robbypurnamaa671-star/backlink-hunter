"""Daily backlink check while the app is running (APScheduler, in-process)."""
from __future__ import annotations

import logging
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.config import settings
from app.jobs.manager import jobs
from app.monitor.checker import run_backlink_checks

log = logging.getLogger("backlink_hunter.scheduler")
_scheduler: Optional[AsyncIOScheduler] = None


async def _daily_check() -> None:
    if jobs.active("monitor"):
        return
    jobs.start("monitor", "Scheduled daily backlink check", lambda j: run_backlink_checks(j))


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        return
    _scheduler = AsyncIOScheduler()
    _scheduler.add_job(_daily_check, "cron", hour=settings.monitor_hour, minute=0, id="daily_backlink_check",
                       misfire_grace_time=6 * 3600, coalesce=True)
    _scheduler.start()


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None

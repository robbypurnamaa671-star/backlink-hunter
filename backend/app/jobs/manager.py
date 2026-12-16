"""Tiny in-process background job runner (no Redis/Celery needed)."""
from __future__ import annotations

import asyncio
import traceback
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Optional


@dataclass
class Job:
    id: str
    kind: str
    label: str
    status: str = "pending"  # pending|running|done|failed|cancelled
    total: int = 0
    done: int = 0
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    finished_at: Optional[str] = None
    error: Optional[str] = None
    result: Any = None
    cancelled: bool = False
    logs: deque = field(default_factory=lambda: deque(maxlen=200))
    task: Optional[asyncio.Task] = field(default=None, repr=False)

    def step(self, n: int = 1) -> None:
        self.done += n

    def log(self, msg: str) -> None:
        self.logs.append(f"{datetime.now().strftime('%H:%M:%S')} {msg}")

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "label": self.label,
            "status": self.status,
            "total": self.total,
            "done": self.done,
            "created_at": self.created_at,
            "finished_at": self.finished_at,
            "error": self.error,
            "result": self.result,
            "logs": list(self.logs)[-50:],
        }


class JobManager:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}

    def start(self, kind: str, label: str, fn: Callable[[Job], Awaitable[None]]) -> Job:
        job = Job(id=uuid.uuid4().hex[:12], kind=kind, label=label)
        self._jobs[job.id] = job

        async def runner() -> None:
            job.status = "running"
            try:
                await fn(job)
                job.status = "cancelled" if job.cancelled else "done"
            except asyncio.CancelledError:
                job.status = "cancelled"
            except Exception as exc:
                job.status = "failed"
                job.error = f"{type(exc).__name__}: {exc}"
                job.log(traceback.format_exc(limit=3))
            finally:
                job.finished_at = datetime.now(timezone.utc).isoformat()

        job.task = asyncio.get_running_loop().create_task(runner())
        self._trim()
        return job

    def get(self, job_id: str) -> Optional[Job]:
        return self._jobs.get(job_id)

    def list(self) -> list[Job]:
        return sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)

    def active(self, kind_prefix: str = "") -> list[Job]:
        return [j for j in self._jobs.values() if j.status in ("pending", "running") and j.kind.startswith(kind_prefix)]

    def cancel(self, job_id: str) -> bool:
        job = self._jobs.get(job_id)
        if not job or job.status not in ("pending", "running"):
            return False
        job.cancelled = True
        job.log("Cancel requested; finishing current domains")
        return True

    def _trim(self, keep: int = 50) -> None:
        finished = [j for j in self.list() if j.status not in ("pending", "running")]
        for j in finished[keep:]:
            self._jobs.pop(j.id, None)


jobs = JobManager()

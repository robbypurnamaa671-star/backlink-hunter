"""Backlink Hunter: FastAPI entry point.

Serves the JSON API under /api and, when the frontend has been built, the
dashboard itself from frontend/dist at http://localhost:8000.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import backlinks, dashboard, domains, opportunities, projects, scans
from app.config import APP_VERSION, ROOT_DIR, settings
from app.db.base import SessionLocal
from app.db.migrate import upgrade_to_head
from app.db.models import DiscoveredDomain

log = logging.getLogger("backlink_hunter")
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"


def _recover_interrupted_scans() -> None:
    """Domains left 'queued'/'scanning' by a previous run go back to 'new'."""
    with SessionLocal() as db:
        for d in db.query(DiscoveredDomain).filter(DiscoveredDomain.status.in_(["queued", "scanning"])):
            d.status = "new"
        db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    upgrade_to_head()
    _recover_interrupted_scans()
    from app.monitor.scheduler import start_scheduler, stop_scheduler

    start_scheduler()
    yield
    stop_scheduler()


app = FastAPI(title="Backlink Hunter", version=APP_VERSION, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (projects.router, domains.router, scans.router, opportunities.router, backlinks.router, dashboard.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    return {"ok": True, "version": APP_VERSION, "database": str(settings.db_path)}


if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        candidate = (FRONTEND_DIST / full_path).resolve()
        if full_path and candidate.is_file() and FRONTEND_DIST in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html")
else:

    @app.get("/", include_in_schema=False)
    def no_frontend():
        return JSONResponse({
            "message": "Backlink Hunter API is running. The dashboard is not built yet: run start.bat "
                       "(or `npm run build` in the frontend folder). API docs: /docs",
        })

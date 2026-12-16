import asyncio
import time

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.scanner import pipeline, service
from app.monitor import checker
from app.scanner.lookups import DnsResult
from tests.conftest import FakeWeb, fixture
from tests.test_scanner import BASE, site_pages


@pytest.fixture
def client(monkeypatch):
    async def ok(host):
        return DnsResult(resolves=True, addresses=["192.0.2.1"])

    monkeypatch.setattr(pipeline, "resolve_dns", ok)
    pages = site_pages()
    pages["https://other.test/robots.txt"] = (404, "", None)
    pages["https://other.test/"] = (200, fixture("spam_home.html"), None)
    pages["https://blog.test/robots.txt"] = (404, "", None)
    pages["https://blog.test/post/"] = (
        200,
        '<html><body><p>Great tips from <a href="https://mysite.test/guide/" rel="nofollow">my guide</a></p></body></html>',
        None,
    )
    web = FakeWeb(pages)
    monkeypatch.setattr(service, "PoliteFetcher", lambda: web.fetcher())
    monkeypatch.setattr(checker, "PoliteFetcher", lambda: web.fetcher())
    with TestClient(app) as c:
        yield c


def wait_job(c, job_id, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        j = c.get(f"/api/jobs/{job_id}").json()
        if j["status"] not in ("pending", "running"):
            return j
        time.sleep(0.1)
    raise AssertionError("job timeout")


def test_end_to_end(client):
    c = client
    assert c.get("/api/health").json()["ok"]
    p = c.post("/api/projects", json={"name": "Garden", "keywords": "gardening, compost", "niche": "garden"}).json()
    pid = p["id"]

    r = c.post("/api/domains", json={"project_id": pid, "domains": "example.net\nhttps://www.example.net/x\nbad domain"})
    assert r.status_code == 201, r.text
    assert r.json()["added"] == 1 and r.json()["invalid"] == ["bad domain"]

    # Add via CSV import (real-looking domains) to check dedupe
    csv_bytes = b"Website,Notes\nhttps://example.com/page,a\nexample.com,b\nexample.org,c\n"
    r = c.post("/api/domains/import", data={"project_id": str(pid)}, files={"file": ("list.csv", csv_bytes, "text/csv")})
    assert r.status_code == 201, r.text
    assert r.json()["added"] == 2

    # Insert fake .test domains directly for scanning
    from app.db.base import SessionLocal
    from app.db.models import DiscoveredDomain

    with SessionLocal() as db:
        a = DiscoveredDomain(project_id=pid, domain="greengarden.test")
        b = DiscoveredDomain(project_id=pid, domain="other.test")
        db.add_all([a, b])
        db.commit()
        ids = [a.id, b.id]

    # Bulk is locked: more than 5 domains refused
    with SessionLocal() as db:
        for i in range(6):
            db.add(DiscoveredDomain(project_id=pid, domain=f"filler{i}.com"))
        db.commit()
    r = c.post("/api/scans", json={"project_id": pid})
    assert r.status_code == 403

    job = c.post("/api/scans", json={"domain_ids": ids, "rdap": False}).json()
    assert job["kind"] == "scan_test"
    job = wait_job(c, job["id"])
    assert job["status"] == "done", job
    assert job["result"]["scanned"] == 2
    assert c.get("/api/settings").json()["bulk_scan_unlocked"] is True

    d = c.get(f"/api/domains/{ids[0]}").json()
    assert d["status"] == "scanned"
    assert d["quality"]["score"] >= 50
    assert "Not Moz" in d["quality"]["disclaimer"]
    assert any(o["opportunity_type"] == "guest_post" and o["verified"] for o in d["opportunities"])
    spam = c.get(f"/api/domains/{ids[1]}").json()
    assert spam["latest_spam_risk"] == "high"

    opps = c.get("/api/opportunities", params={"project_id": pid}).json()
    assert opps["total"] >= 1
    oid = opps["items"][0]["id"]
    assert c.patch(f"/api/opportunities/{oid}", json={"status": "saved"}).json()["status"] == "saved"

    r = c.patch(f"/api/domains/{ids[0]}", json={"opportunity_status": "contacted", "publishing_requirements": "1200+ words"})
    assert r.json()["opportunity_status"] == "contacted"
    assert c.post("/api/notes", json={"domain_id": ids[0], "body": "Pitched on Monday"}).status_code == 201

    lst = c.get("/api/domains", params={"project_id": pid, "sort": "score", "order": "desc", "status": "scanned"}).json()
    assert lst["items"][0]["domain"] == "greengarden.test"

    csv_text = c.get("/api/domains/export.csv", params={"project_id": pid}).text
    assert "greengarden.test" in csv_text and "Pitched on Monday" in csv_text
    assert "guest_post" in c.get("/api/opportunities/export.csv", params={"project_id": pid}).text

    dash = c.get("/api/dashboard", params={"project_id": pid}).json()
    assert dash["totals"]["analyzed"] == 2
    assert dash["totals"]["publishing_opportunities"] >= 1

    q = c.post("/api/discovery/queries", json={"project_id": pid}).json()
    assert any('"gardening" "write for us"' == x["query"] for x in q["queries"])


def test_backlink_monitor(client):
    c = client
    pid = c.post("/api/projects", json={"name": "Mine"}).json()["id"]
    r = c.post("/api/backlinks", json={
        "project_id": pid, "source_url": "https://blog.test/post/", "target_url": "https://mysite.test/guide",
        "anchor_text": "my guide", "expected_rel": "dofollow"})
    # .test domains fail strict validation; use direct insert instead
    assert r.status_code == 422
    from app.db.base import SessionLocal
    from app.db.models import Backlink

    with SessionLocal() as db:
        b = Backlink(project_id=pid, source_url="https://blog.test/post/", target_url="https://mysite.test/guide",
                     expected_rel="dofollow")
        db.add(b)
        db.commit()
        bid = b.id
    job = c.post("/api/backlinks/check", json={"ids": [bid]}).json()
    job = wait_job(c, job["id"])
    assert job["status"] == "done", job
    bl = c.get(f"/api/backlinks/{bid}").json()
    assert bl["status"] == "rel_changed"  # it is nofollow, we expected dofollow
    assert bl["actual_rel"] == "nofollow"
    assert bl["checks"][0]["link_found"] is True


def test_check_link_states():
    web = FakeWeb({
        "https://s.test/robots.txt": (404, "", None),
        "https://s.test/a": (200, '<a href="https://t.test/page/">x</a>', None),
        "https://s.test/b": (200, '<a href="https://t.test/other">x</a>', None),
        "https://s.test/c": (200, "<p>nothing</p>", None),
        "https://s.test/d": (200, '<a rel="sponsored nofollow" href="https://t.test/page">x</a>', None),
    })

    async def go():
        async with web.fetcher() as f:
            return [
                (await checker.check_link(f, "https://s.test/a", "https://t.test/page", "dofollow")).status,
                (await checker.check_link(f, "https://s.test/b", "https://t.test/page", "dofollow")).status,
                (await checker.check_link(f, "https://s.test/c", "https://t.test/page", "dofollow")).status,
                (await checker.check_link(f, "https://s.test/d", "https://t.test/page", "sponsored")).status,
                (await checker.check_link(f, "https://s.test/zzz", "https://t.test/page", "dofollow")).status,
            ]

    assert asyncio.run(go()) == ["active", "wrong_target", "missing", "active", "unreachable"]

import asyncio

import pytest

from app.opportunities.detector import verify_page
from app.quality.score import compute_quality
from app.scanner import pipeline
from app.scanner.domains import dedupe_domains, normalize_domain
from app.scanner.html import extract_emails, parse_page
from app.scanner.lookups import DnsResult, parse_rdap
from tests.conftest import FakeWeb, fixture

BASE = "https://greengarden.test"


def site_pages(robots: str = "User-agent: *\nDisallow: /private/\nSitemap: https://greengarden.test/sitemap.xml\n"):
    return {
        f"{BASE}/robots.txt": (200, robots, {"content-type": "text/plain"}),
        f"{BASE}/": (200, fixture("home.html"), None),
        f"{BASE}/sitemap.xml": (
            200,
            "<?xml version='1.0'?><urlset><url><loc>https://greengarden.test/</loc></url>"
            "<url><loc>https://greengarden.test/how-to-grow-tomatoes-in-pots/</loc></url>"
            "<url><loc>https://greengarden.test/guest-post-guidelines/</loc></url></urlset>",
            {"content-type": "application/xml"},
        ),
        f"{BASE}/about-us/": (200, fixture("about.html"), None),
        f"{BASE}/contact/": (200, fixture("contact.html"), None),
        f"{BASE}/write-for-us/": (200, fixture("write_for_us.html"), None),
        f"{BASE}/resources/": (200, fixture("resources.html"), None),
        f"{BASE}/how-to-grow-tomatoes-in-pots/": (200, fixture("article.html"), None),
        f"{BASE}/best-compost-for-raised-beds/": (200, fixture("article.html"), None),
    }


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch):
    async def ok(host):
        return DnsResult(resolves=True, addresses=["192.0.2.1"])

    monkeypatch.setattr(pipeline, "resolve_dns", ok)


def run(coro):
    return asyncio.run(coro)


# ----------------------------------------------------------------- domains
def test_normalize_domain():
    assert normalize_domain("https://www.Example.com/path?q=1") == "example.com"
    assert normalize_domain("blog.example.co.uk") == "blog.example.co.uk"
    assert normalize_domain("not a domain") is None
    assert normalize_domain("localhost") is None
    unique, invalid = dedupe_domains(["example.com", "http://example.com/", "WWW.EXAMPLE.COM", "foo.org", "???"])
    assert unique == ["example.com", "foo.org"]
    assert invalid == ["???"]


def test_extract_emails_including_obfuscated():
    emails = extract_emails("Write to editor@site.com or hello [at] site [dot] com. logo@2x.png")
    assert emails == ["editor@site.com", "hello@site.com"]


def test_parse_page_basics():
    page = parse_page(fixture("home.html"), f"{BASE}/")
    assert page.title.startswith("Green Garden Tips")
    assert page.meta_description
    assert page.html_lang == "en-AU"
    assert page.has_rss and page.has_newsletter and page.has_article and page.has_author
    assert any(l.url == f"{BASE}/write-for-us/" for l in page.internal_links)
    ext = [l for l in page.external_links if "rhs.org.uk" in l.url][0]
    assert "nofollow" in ext.rel
    assert len(page.social_links) == 2


# ----------------------------------------------------------- opportunities
def test_verify_real_guest_post_page():
    page = parse_page(fixture("write_for_us.html"), f"{BASE}/write-for-us/")
    v = verify_page(page, 200, 10)
    assert v.opportunity_type == "guest_post"
    assert v.accepts_submissions == "yes"
    assert v.verified
    assert v.confidence >= 0.6
    assert v.contact_email == "editor@greengarden.test"
    assert any("1200-2000 words" in r for r in v.requirements)
    assert v.evidence


def test_closed_submissions_are_not_opportunities():
    page = parse_page(fixture("write_for_us_closed.html"), f"{BASE}/write-for-us/")
    v = verify_page(page, 200, 10)
    assert v.accepts_submissions == "no"
    assert not v.verified
    assert v.confidence < 0.3


def test_keyword_alone_is_not_enough():
    # URL says "contribute" but the page is about donations.
    page = parse_page(fixture("keyword_only.html"), f"{BASE}/contribute/")
    v = verify_page(page, 200, 8)
    assert not v.verified
    assert v.accepts_submissions != "yes"


def test_resource_page_detected_by_structure():
    page = parse_page(fixture("resources.html"), f"{BASE}/resources/")
    v = verify_page(page, 200, 5)
    assert v.opportunity_type == "resource_page"
    assert v.accepts_submissions == "yes"


def test_404_page_rejected():
    page = parse_page("<html><title>Page not found</title><body>Sorry</body></html>", f"{BASE}/write-for-us/")
    v = verify_page(page, 404, 10)
    assert v.accepts_submissions == "no"
    assert v.confidence == 0


# --------------------------------------------------------------- pipeline
def test_full_scan_of_fake_site():
    web = FakeWeb(site_pages())

    async def go():
        async with web.fetcher() as f:
            return await pipeline.scan_domain("greengarden.test", f, keywords=["gardening", "compost", "seo"], do_rdap=False)

    out = run(go())
    assert out.status == "scanned", out.message
    f = out.fields
    assert f["http_status"] == 200
    assert f["https_available"] is True
    assert f["title"].startswith("Green Garden Tips")
    assert f["language"] == "en"
    assert f["country"] == "AU" and f["country_source"] == "html_lang_region"
    assert f["robots_txt_found"] is True
    assert f["sitemap_found"] is True
    assert "hello@greengarden.test" in f["contact_emails"]
    assert f["category"] == "Home & Garden"
    types = {v.opportunity_type: v for v in out.opportunities}
    assert types["guest_post"].verified
    assert f"{BASE}/write-for-us/" in f["guideline_pages"]
    assert out.signals["key_pages"]["about"] and out.signals["key_pages"]["contact"]
    assert out.signals["keyword_hits"]["gardening"] > 0
    # Never more requests than the configured page budget plus robots/sitemaps/homepage.
    assert len(web.requests) <= 20

    q = compute_quality(f, ["gardening", "compost", "seo"], "garden")
    assert 50 <= q.score <= 100
    assert q.spam_risk == "low"
    assert q.factors["topical_relevance"]["available"]


def test_robots_disallow_blocks_scan():
    web = FakeWeb(site_pages(robots="User-agent: *\nDisallow: /\n"))

    async def go():
        async with web.fetcher() as f:
            return await pipeline.scan_domain("greengarden.test", f, do_rdap=False)

    out = run(go())
    assert out.status == "blocked"
    # Only robots.txt may be requested, never the blocked pages.
    assert all(u.endswith("/robots.txt") for u in web.requests)


def test_robots_specific_disallow_is_respected():
    pages = site_pages(robots="User-agent: *\nDisallow: /write-for-us/\n")
    web = FakeWeb(pages)

    async def go():
        async with web.fetcher() as f:
            return await pipeline.scan_domain("greengarden.test", f, do_rdap=False)

    out = run(go())
    assert out.status == "scanned"
    assert f"{BASE}/write-for-us/" not in web.requests


def test_access_restricted_is_recorded_not_bypassed():
    pages = {
        f"{BASE}/robots.txt": (404, "", None),
        f"{BASE}/": (403, "<html><title>Just a moment...</title><body>challenge-platform</body></html>", None),
    }
    web = FakeWeb(pages)

    async def go():
        async with web.fetcher() as f:
            return await pipeline.scan_domain("greengarden.test", f, do_rdap=False)

    out = run(go())
    assert out.status == "blocked"
    assert "not bypassed" in out.fields["blocked_reason"]


def test_spam_site_gets_high_risk():
    pages = {
        "https://spammy.test/robots.txt": (404, "", None),
        "https://spammy.test/": (200, fixture("spam_home.html"), None),
    }
    web = FakeWeb(pages)

    async def go():
        async with web.fetcher() as f:
            return await pipeline.scan_domain("spammy.test", f, do_rdap=False)

    out = run(go())
    q = compute_quality(out.fields, [], None)
    assert q.spam_risk == "high"
    assert q.score <= 40
    assert "Topical relevance" in q.unavailable


def test_per_host_delay_is_applied():
    web = FakeWeb(site_pages())

    async def go():
        import time

        async with web.fetcher(per_host_delay=0.2) as f:
            t = time.monotonic()
            await f.fetch(f"{BASE}/")
            await f.fetch(f"{BASE}/about-us/")
            return time.monotonic() - t

    # robots + 2 pages on one host => at least 2 delays
    assert run(go()) >= 0.4


def test_parse_rdap():
    data = {
        "events": [
            {"eventAction": "registration", "eventDate": "1995-08-14T04:00:00Z"},
            {"eventAction": "expiration", "eventDate": "2030-08-13T04:00:00Z"},
        ],
        "entities": [{"roles": ["registrar"], "vcardArray": ["vcard", [["version", {}, "text", "4.0"], ["fn", {}, "text", "Example Registrar, Inc."]]]}],
    }
    r = parse_rdap(data)
    assert r.registration_date == "1995-08-14"
    assert r.registrar == "Example Registrar, Inc."

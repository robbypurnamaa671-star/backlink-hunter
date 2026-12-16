"""Live small-batch scanner test (does not write to the database).

    python -m app.tools.live_test example.com python.org yourblog.com

Scans at most 5 domains with the real, polite crawler and prints what it found,
so you can check the scanner works on your network before bulk scanning.
"""
from __future__ import annotations

import asyncio
import sys

from app.crawler.fetcher import PoliteFetcher
from app.quality.score import compute_quality
from app.scanner.domains import dedupe_domains
from app.scanner.lookups import RdapClient
from app.scanner.pipeline import scan_domain

DEFAULT = ["example.com", "python.org"]


def _v(x):
    return "unavailable" if x in (None, "", []) else x


async def main(args: list[str]) -> int:
    domains, invalid = dedupe_domains(args or DEFAULT)
    if invalid:
        print("Ignored invalid input:", ", ".join(invalid))
    domains = domains[:5]
    print(f"Live test: scanning {len(domains)} domain(s) politely (this takes about a minute each)...\n")
    ok = 0
    async with PoliteFetcher() as fetcher:
        rdap = RdapClient()
        for d in domains:
            out = await scan_domain(d, fetcher, rdap=rdap)
            f = out.fields
            print(f"== {d}: {out.status.upper()} ({out.message}) in {out.duration_ms / 1000:.0f}s, {out.pages_fetched} requests")
            for key in ("http_status", "https_available", "title", "language", "country", "category",
                        "robots_txt_found", "sitemap_found", "registration_date", "registrar",
                        "internal_pages_count", "external_links_count", "contact_emails"):
                print(f"   {key:22} {_v(f.get(key))}")
            for v in out.opportunities:
                print(f"   opportunity: {v.opportunity_type} | accepts={v.accepts_submissions} | "
                      f"confidence={v.confidence} | {v.url}")
            if out.status == "scanned":
                ok += 1
                q = compute_quality(f)
                print(f"   BH Quality Score {q.score}/100, spam risk {q.spam_risk}"
                      + (f" (unavailable: {', '.join(q.unavailable)})" if q.unavailable else ""))
            print()
    print(f"{ok}/{len(domains)} domains scanned successfully.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))

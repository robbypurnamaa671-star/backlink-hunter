import os
import sys
import tempfile
from pathlib import Path

# Use a throwaway database for tests, before the app is imported.
_tmp = tempfile.mkdtemp(prefix="bh_test_")
os.environ["BH_DB_PATH"] = str(Path(_tmp) / "test.db")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402
import pytest  # noqa: E402

from app.crawler.fetcher import PoliteFetcher  # noqa: E402


class FakeWeb:
    """Serve a dict of {url: (status, body, headers)} through httpx.MockTransport."""

    def __init__(self, pages: dict):
        self.pages = pages
        self.requests: list[str] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.requests.append(url)
        if url not in self.pages:
            return httpx.Response(404, text="<html><head><title>404 Not Found</title></head><body>Page not found</body></html>",
                                  headers={"content-type": "text/html"})
        status, body, headers = self.pages[url]
        headers = {"content-type": "text/html; charset=utf-8", **(headers or {})}
        return httpx.Response(status, text=body, headers=headers)

    def fetcher(self, **kw) -> PoliteFetcher:
        return PoliteFetcher(transport=httpx.MockTransport(self.handler), per_host_delay=kw.pop("per_host_delay", 0.0), **kw)


@pytest.fixture
def fakeweb():
    return FakeWeb


FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")

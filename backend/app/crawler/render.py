"""Optional JavaScript rendering with Playwright.

Only used when BH_USE_PLAYWRIGHT=true, Playwright is installed, and a page
looks JavaScript-rendered (almost no text but many scripts). The caller must
already have checked robots.txt for the URL. No clicks, no form input, no
login: the page is loaded once and its HTML read.
"""
from __future__ import annotations

import asyncio
from typing import Optional

from app.config import settings

_lock = asyncio.Lock()


def playwright_available() -> bool:
    try:
        import playwright  # noqa: F401
    except ImportError:
        return False
    return True


async def render_html(url: str, timeout_ms: int = 20000) -> Optional[str]:
    if not settings.use_playwright or not playwright_available():
        return None
    from playwright.async_api import async_playwright

    async with _lock:  # one browser page at a time keeps it light
        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                try:
                    context = await browser.new_context(user_agent=settings.user_agent, java_script_enabled=True)
                    page = await context.new_page()
                    await page.goto(url, wait_until="networkidle", timeout=timeout_ms)
                    return await page.content()
                finally:
                    await browser.close()
        except Exception:
            return None

"""Optional Chromium implementation; requires the browser extra.

Use only when a permitted live integration route is documented.
"""

from typing import Any


class PlaywrightChromiumDriver:
    """Simple visible Chromium session without stealth or evasion behaviors."""

    def __init__(self) -> None:
        self._playwright: Any = None
        self._browser: Any = None
        self._page: Any = None

    async def start(self) -> None:
        from playwright.async_api import async_playwright

        self._playwright = await async_playwright().start()
        try:
            self._browser = await self._playwright.chromium.launch(headless=False)
            self._page = await self._browser.new_page()
        except Exception:
            await self.close()
            raise

    async def open(self, url: str) -> None:
        if self._page is None:
            raise RuntimeError("start the browser before navigation")
        await self._page.goto(url, wait_until="domcontentloaded")

    async def visible_text(self) -> str:
        if self._page is None:
            raise RuntimeError("browser is not started")
        return await self._page.locator("body").inner_text(timeout=30000)

    async def close(self) -> None:
        if self._browser is not None:
            await self._browser.close()
            self._browser = None
        if self._playwright is not None:
            await self._playwright.stop()
            self._playwright = None
        self._page = None

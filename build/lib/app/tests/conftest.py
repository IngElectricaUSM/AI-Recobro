import asyncio

import pytest


@pytest.fixture(scope="session")
def require_chromium() -> None:
    pytest.importorskip("playwright")

    async def _launch_chromium() -> None:
        from playwright.async_api import async_playwright

        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            await browser.close()

    try:
        asyncio.run(_launch_chromium())
    except Exception as error:
        pytest.skip(f"Playwright chromium is not available: {error}")

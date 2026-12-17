"""Offline smoke test with real Chromium and locally fulfilled HTTP responses."""
import asyncio

from playwright.async_api import async_playwright

from empire.ebay import Unavailable
from empire.wallapop import read_search


async def run():
    async with async_playwright() as driver:
        browser = await driver.chromium.launch()
        tab = await browser.new_page(service_workers="block")

        async def mock(route):
            if route.request.url.endswith("/denied"):
                await route.fulfill(status=403, body="denied")
            elif route.request.url.startswith("https://es.wallapop.com/"):
                await route.fulfill(content_type="text/html", body="""
                    <script>fetch('https://api.wallapop.com/api/v3/search')</script>""")
            else:
                await route.fulfill(json={"search_objects":[]},
                                    headers={"Access-Control-Allow-Origin":"*"})

        await tab.route("**/*",mock)
        assert await read_search(tab,"https://es.wallapop.com/lab") == {"search_objects":[]}
        try:
            await read_search(tab,"https://es.wallapop.com/denied")
        except Unavailable as exc:
            assert exc.reason == "acceso denegado"
        else:
            raise AssertionError("403")
        await browser.close()
        print("Chromium offline OK")


if __name__ == "__main__":
    asyncio.run(run())

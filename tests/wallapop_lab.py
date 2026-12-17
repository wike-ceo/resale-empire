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
                await route.fulfill(status=code, body="denied")
            elif route.request.url.startswith("https://es.wallapop.com/"):
                await route.fulfill(content_type="text/html", body="""
                    <script>fetch('https://api.wallapop.com/api/v3/search')</script>""")
            else:
                await route.fulfill(status=code, json={"search_objects":[]},
                                    headers={"Access-Control-Allow-Origin":"*"})

        code = 200
        await tab.route("**/*",mock)
        assert await read_search(tab,"https://es.wallapop.com/lab") == {"search_objects":[]}
        for code in (401, 403):
            for stage, path in (("documento", "denied"), ("búsqueda", "lab")):
                try:
                    await read_search(tab, "https://es.wallapop.com/" + path)
                except Unavailable as exc:
                    expected = f"acceso denegado · {stage} · HTTP {code}"
                    assert exc.reason == expected, exc.reason
                    assert exc.wait == 253402300799
                    print("Simulación OK", stage, code)
                else:
                    raise AssertionError((stage, code))
        await browser.close()
        print("Chromium offline OK")


if __name__ == "__main__":
    asyncio.run(run())

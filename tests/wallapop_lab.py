"""Offline smoke test with real Chromium and locally fulfilled HTTP responses."""
import argparse
import asyncio
from time import monotonic

from playwright.async_api import async_playwright

from empire.ebay import Unavailable
from empire.wallapop import read_search


async def run(edge=False):
    async with async_playwright() as driver:
        name = "Edge" if edge else "Chromium"
        started = monotonic()
        browser = await driver.chromium.launch(**({"channel": "msedge"} if edge else {}))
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
        await tab.route("**/*", mock)
        print(name, "arranque en laboratorio (ms)", round(1000 * (monotonic() - started)))
        assert await read_search(tab,"https://es.wallapop.com/lab") == {"search_objects":[]}
        for code in (401, 403):
            for stage, path in (("documento", "denied"), ("búsqueda", "lab")):
                began = monotonic()
                try:
                    await read_search(tab, "https://es.wallapop.com/" + path)
                except Unavailable as exc:
                    expected = f"acceso denegado · {stage} · HTTP {code}"
                    assert exc.reason == expected, exc.reason
                    assert exc.wait == 253402300799
                    print("Simulación OK", stage, code, round(1000 * (monotonic() - began)), "ms")
                else:
                    raise AssertionError((stage, code))
        await browser.close()
        print(name, "offline OK")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Laboratorio local con respuestas simuladas")
    parser.add_argument("--edge", action="store_true", help="Usar Edge en una sesión temporal")
    asyncio.run(run(parser.parse_args().edge))

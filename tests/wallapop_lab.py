"""Offline smoke test with real browser and locally fulfilled HTTP responses."""

import argparse
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch

from empire import wallapop
from empire.ebay import Unavailable

CASES = ("documento-401", "documento-403", "busqueda-401", "busqueda-403", "reto")


def handler(case):
    hits = {"n": 0}
    stage, _, code = case.partition("-")

    async def mock(route):
        url = route.request.url
        if url.endswith("/lab"):
            hits["n"] += 1
            if stage == "reto" and hits["n"] == 1:
                await route.fulfill(
                    content_type="text/html",
                    body=(
                        "<title>Just a moment...</title>"
                        "<script>setTimeout(()=>location.reload(),300)</script>"
                    ),
                )
            elif stage == "documento":
                await route.fulfill(status=int(code), body="denied")
            else:
                await route.fulfill(
                    content_type="text/html",
                    body=(
                        "<title>Wallapop</title>"
                        "<script>fetch('https://api.wallapop.com/api/v3/search/section')</script>"
                    ),
                )
        elif "api.wallapop.com" in url:
            await route.fulfill(
                status=int(code) if stage == "busqueda" else 200,
                json={"data": {"section": {"items": []}}, "meta": {}},
                headers={"Access-Control-Allow-Origin": "*"},
            )
        else:
            await route.fulfill(
                content_type="text/html", body="<title>Wallapop</title>"
            )

    return mock


async def offline():
    wallapop.CHALLENGE_BUDGET = 1500
    for case in CASES:
        source = wallapop.Browse(handler(case))
        began = monotonic()
        try:
            data = await source.capture("https://es.wallapop.com/lab")
        except Unavailable as exc:
            assert exc.reason.startswith("acceso denegado") or exc.reason.startswith(
                "reto no resuelto"
            ), exc.reason
            print("OK", case, round(1000 * (monotonic() - began)), "ms", exc.reason)
        else:
            assert case == "reto", case
            assert data["data"]["section"]["items"] == []
            print("OK", case, round(1000 * (monotonic() - began)), "ms resuelto")
        finally:
            await source.aclose()
    print("offline OK")


async def live():
    source = wallapop.Browse()
    began = monotonic()
    try:
        data = await source.capture(
            "https://es.wallapop.com/app/search?order_by=newest&keywords=consola"
        )
        print(
            "vivo OK",
            len(data["data"]["section"]["items"]),
            "anuncios",
            round(1000 * (monotonic() - began)),
            "ms",
        )
    except Unavailable as exc:
        print("vivo FALLO", round(1000 * (monotonic() - began)), "ms", exc.reason)
    finally:
        await source.aclose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Laboratorio local y consulta viva")
    parser.add_argument(
        "--edge", action="store_true", help="Reiniciar la escalera por Edge"
    )
    parser.add_argument("--live", action="store_true", help="Una consulta real")
    options = parser.parse_args()
    if options.live:
        if options.edge:
            wallapop.LADDER_FILE.unlink(missing_ok=True)
        asyncio.run(live())
    else:
        with (
            TemporaryDirectory(ignore_cleanup_errors=True) as root,
            patch.object(wallapop, "CONTEXT_DIR", Path(root) / "perfil"),
            patch.object(wallapop, "LADDER_FILE", Path(root) / "escalon.txt"),
        ):
            asyncio.run(offline())

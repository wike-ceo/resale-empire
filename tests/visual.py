"""Loopback Chromium UI contract. Synthetic operations only, in a disposable SQLite DB."""

import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import median
from unittest.mock import patch

from empire.alerts import Favorite
from tests.test_capital import op
from tests.ui_lab import DEMO, Fixtures, local_server, open_panel

PRODUCTS = [
    ("Auriculares Studio Pro", "Audio", 8800, 15800),
    ("Cámara compacta X3", "Fotografía", 22200, 34500),
    ("Consola portátil OLED", "Consolas", 14000, 23800),
    ("Taladro inalámbrico V18", "Herramientas", 5900, 10600),
    ("Teléfono Mini 128 GB", "Móviles", 15500, 24000),
    ("Guitarra acústica D12", "Instrumentos", 17500, 26000),
    ("Bicicleta urbana L", "Deporte", 18500, 24500),
    ("Objetivo 35 mm f/2", "Fotografía", 20900, 32800),
    ("Altavoz Pulse", "Audio", 6500, 11000),
    ("Consola edición digital", "Consolas", 31500, 41000),
    ("Cámara híbrida S2", "Fotografía", 32200, 41200),
    ("Piano digital K80", "Instrumentos", 28400, 35500),
    ("Portátil 14 pulgadas", "Informática", 36800, 45200),
]
SCREENS = [
    "home",
    "opportunities",
    "markets",
    "intelligence",
    "notifications",
    "system",
]
SIZES = {
    320: 700,
    360: 800,
    390: 844,
    412: 915,
    768: 1024,
    1024: 768,
    1280: 880,
    1920: 1080,
}


def market():
    now = datetime.now(UTC)
    first = Fixtures(DEMO)._read()[0]
    rows = []
    for i, (name, category, cost, price) in enumerate(PRODUCTS):
        sales = [
            sale.model_copy(
                update={
                    "sale_id": f"sale{i}_{j}",
                    "amount": price + j * 390,
                    "sold_at": now - timedelta(days=1 + j * 4),
                    "days": (i + j) % 9 + 3,
                }
            )
            for j, sale in enumerate(first.sales)
        ]
        rows.append(
            first.model_copy(
                update={
                    "external_id": f"demo-{i}",
                    "brand": "Serie",
                    "model": f"M{i}",
                    "title": name,
                    "description": "Ejemplo sintético para validar la interfaz local.",
                    "category": category,
                    "condition": "Buen estado",
                    "location": "Madrid",
                    "price": cost,
                    "sales": sales,
                    "created": now - timedelta(minutes=40 + i * 18),
                    "updated": now - timedelta(minutes=10),
                }
            )
        )
    return rows


def seed(store, rows):
    now = datetime.now(UTC)
    with patch("empire.finance.datetime", wraps=datetime) as clock:

        def record(d, *args):
            clock.now.return_value = now - timedelta(days=d)
            store.movement(op(record.revision, *args))
            record.revision += 1

        record.revision = 0
        record(30, "initial", 315000)
        record(30, "available", 315000)
        for i, gain in enumerate(
            [
                20,
                53,
                18,
                42,
                -37,
                16,
                19,
                89,
                12,
                48,
                -17,
                0,
                45,
                38,
                -42,
                66,
                8,
                90,
                11,
                -22,
                5,
                74,
                19,
                81,
                -28,
                47,
                80,
                40,
            ]
        ):
            item = f"ejemplo-{i}"
            record(29 - i, "buy", 15500, item)
            record(28 - i, "sell", 15500 + gain * 100, item)
    store.ingest(rows)
    store.favorite(Favorite(item="demo-4", enabled=True))
    for idx in (9, 10, 11, 12):
        store.movement(
            op(record.revision, "buy", rows[idx].price, rows[idx].external_id)
        )
        record.revision += 1


def goto(page, key):
    t = time.perf_counter()
    if page.viewport_size["width"] > 970:
        page.locator('#rail [data-route="' + key + '"]').click()
    elif key in ("home", "opportunities", "markets", "notifications"):
        page.locator('#dock [data-route="' + key + '"]').click()
    else:
        page.click("#menu")
        page.locator('#drawer [data-route="' + key + '"]').click()
    page.wait_for_selector("#" + key, state="visible")
    return (time.perf_counter() - t) * 1000


def check(page, key):
    page.wait_for_function("document.querySelector('#'+currentRoute).hidden===false")
    if key == "home":
        page.wait_for_selector("#chart svg")
    if key == "notifications":
        page.wait_for_selector("#notices section")
    page.evaluate("window.scrollTo(0,0)")
    width = page.viewport_size["width"]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (
        key,
        width,
        page.evaluate("document.documentElement.scrollWidth"),
    )
    assert page.evaluate(
        "Array.from(document.querySelectorAll('dialog[open]')).every(d=>d.scrollWidth<=d.clientWidth+1)"
    ), (key, width, "dialog")


def visual(b, url, token, output):
    times = []
    for w, h in SIZES.items():
        page, errors, _, _, ready = open_panel(b, url, token, w, h)
        assert (
            page.locator("#rail nav [data-route]").evaluate_all(
                "links => links.map(link => link.dataset.route)"
            )
            == SCREENS
        )
        assert page.locator("#drawer nav [data-route]").count() == len(SCREENS)
        assert not page.locator("#edit").is_visible()
        assert not page.locator(
            'script[src="/commercial.js"],script[src="/performance.js"]'
        ).count()
        page.on(
            "console",
            lambda m, errors=errors: (
                errors.append(m.text[:120]) if m.type == "error" else None
            ),
        )

        def snap(key, theme, page=page, w=w):
            check(page, key)
            if output and w in (390, 768, 1280):
                # Every screenshot carries a label, including the manual journal fixture.
                page.evaluate("""() => {
                    document.querySelector('#origin').textContent='Demo sintética';
                    const modal=document.querySelector('dialog[open] h2');
                    if(modal&&!modal.querySelector('.chip'))modal.append(pill('Demo sintética','warning'));
                }""")
                page.mouse.move(1, 1)
                page.screenshot(path=output / f"{w}-{theme}-{key}.png")

        for theme in ["dark", "light"] if w in (390, 768, 1280) else ["dark"]:
            if theme == "light":
                page.click("#theme")
            assert page.evaluate("document.documentElement.dataset.theme") == theme
            for key in SCREENS:
                times.append(goto(page, key))
                snap(key, theme)
                if key == "opportunities":
                    page.locator(".offer button.primary").first.click()
                    page.wait_for_selector("#detailBody .metrics")
                    snap("detail", theme)
                    page.keyboard.press("Escape")
                    assert not page.locator("#compare, #comparison, .pick").count()
                    assert not page.locator("#simulation, #hypothesis, #lab").count()
                    assert not page.locator("#cards .forecastData").count()
                    assert page.locator("#categorySelect optgroup").count() >= 17
        assert not errors, errors
        print("OK", w, round(ready), "ms", flush=True)
        page.close()
    print("median Chromium navigation ms", round(median(times), 2))


if __name__ == "__main__":
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if output:
        output.mkdir(exist_ok=True, parents=True)
    rows = market()
    with local_server(rows, lambda s: seed(s, rows)) as (b, url, t, store):
        visual(b, url, t, output)

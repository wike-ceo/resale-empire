"""Loopback-only panel interactions, including failure recovery and persistence."""

import json
import time
from pathlib import Path
from statistics import median

from playwright.sync_api import expect

from empire import pagination
from empire.domain import Search
from tests.ui_lab import retained_view
from tests.visual import goto, local_server, market, open_panel, seed


def exercise(browser, url, token, store):
    page, errors, calls, _, _ = open_panel(browser, url, token, 412, 915)
    page.wait_for_selector("#chart .trace")
    page.click("[data-mode=income]")
    expect(page.locator("#chart .trace")).to_have_count(2)
    page.locator("#chart input").focus()
    page.keyboard.press("Home")
    expect(page.locator("#chart input")).to_have_value("0")
    page.select_option("#period", "1")
    expect(page.locator("#chart")).to_contain_text("dos fechas")
    page.select_option("#period", "custom")
    page.fill("#customRange [name=start]", "2025-01-01")
    page.fill("#customRange [name=end]", "2032-01-01")
    page.click("#customRange button")
    page.wait_for_selector("#chart .trace")

    goto(page, "opportunities")
    expect(page.locator("#filterForm")).to_be_hidden()
    categories = page.locator("#categorySelect")
    expect(categories.locator("optgroup")).to_have_count(18)
    assert categories.locator("optgroup option").count() >= 333
    extra = categories.locator('optgroup[label="Otras categorías observadas"]')
    expect(extra).to_contain_text("Sin clasificar")
    expect(extra).to_contain_text("Audio")
    categories.select_option("Coches")
    expect(page.locator("#cards")).to_contain_text("Sin coincidencias")
    categories.select_option("Sin clasificar")
    expect(page.locator(".offer")).to_have_count(1)
    expect(page.locator(".offer")).to_contain_text("Piano digital")
    for label in (
        "Motor y accesorios",
        "Recambios de coches y furgonetas · Accesorios",
    ):
        with page.expect_response(lambda r: "/api/dashboard?" in r.url):
            categories.select_option(label)
        expect(page.locator(".offer")).to_have_count(1)
        expect(page.locator(".offer")).to_contain_text("Portátil 14 pulgadas")
    expect(page.locator("#pageReport")).to_contain_text(
        "2 anuncios únicos · Total desconocido"
    )
    expect(page.locator("#pageReport")).not_to_contain_text("≈0")
    categories.select_option("")
    expect(page.locator(".offer")).to_have_count(12)
    page.click("#showFilters")
    page.fill("#criteria [name=minimum]", "100")
    page.fill("#criteria [name=maximum]", "145")
    page.click("#filterForm .primary")
    expect(page.locator(".offer")).to_have_count(1)
    page.click("#layout [data-mode=table]")
    expect(page.locator("#cards table")).to_contain_text("Consola portátil")
    page.click("#layout [data-mode=list]")
    expect(page.locator(".offer")).to_contain_text("Mediana vendida")
    page.click("#filterForm [type=reset]")
    expect(page.locator(".offer")).to_have_count(12)
    page.click("#showFilters")
    samples = []
    for query in ["studio", "acustica", "taladro", "oled", "teléfono"]:
        start = time.perf_counter()
        page.fill("#term", query)
        page.wait_for_function(
            "q=>filters.term===q && !el('cards').hasAttribute('aria-busy')", arg=query
        )
        samples.append(1000 * (time.perf_counter() - start))
        expect(page.locator(".offer")).to_have_count(1)
    print("Búsqueda, mediana con debounce (ms)", round(median(samples), 2), flush=True)
    page.fill("#term", "")
    expect(page.locator(".offer")).to_have_count(12)
    expect(page.locator("#matches")).to_contain_text("13 anuncios")
    page.locator("#pager").get_by_text("Siguiente").click()
    expect(page.locator(".offer")).to_have_count(1)
    page.locator("#pager").get_by_text("Anterior").click()
    expect(page.locator(".offer")).to_have_count(12)
    assert not page.locator("#comparison, #compare, .pick").count()
    page.fill("#term", "studio")
    expect(page.locator(".offer")).to_have_count(1)
    expect(page.locator(".offer .productHead h3")).to_have_text(
        "Auriculares Studio Pro"
    )
    page.click(".offer .primary")
    expect(page.locator("#detailBody")).to_contain_text("Datos insuficientes")
    assert not any("ebayimg" in c for c in calls)
    page.locator("#detailBody").get_by_role(
        "button", name="Cargar fotos externas", exact=False
    ).click()
    expect(page.locator("#detailBody")).to_contain_text("Foto no disponible")
    page.keyboard.press("Escape")
    page.click("#theme")
    assert page.evaluate("document.documentElement.dataset.theme") == "light"

    retained_view(page, "ledger")
    page.select_option("#ledgerFilter [name=kind]", "sell")
    page.click("#ledgerFilter .primary")
    expect(page.locator("#ledgerResult h2")).to_have_text("28 movimientos")
    with page.expect_download() as downloaded:
        page.click("#export")
    document = json.loads(Path(downloaded.value.path()).read_text())
    assert len(document["rows"]) == 28 and all(
        row["kind"] == "sell" for row in document["rows"]
    )
    assert token not in str(document) and "payload" not in str(document)

    goto(page, "notifications")
    page.wait_for_selector("#notices .unread")
    page.locator("#notices").get_by_role(
        "button", name="Marcar como leído"
    ).first.click()
    expect(page.locator("#notices .read")).to_have_count(1)
    page.select_option("#inboxFilter [name=group]", "kind")
    page.wait_for_selector("#notices h3")
    page.click("#readAll")
    expect(page.locator("#inboxTitle")).to_have_text("0 avisos nuevos")
    assert store.dashboard()["summary"]["unread"] == 0
    page.check("#inboxFilter [name=unread]")
    expect(page.locator("#notices")).to_contain_text("Sin avisos")

    retained_view(page, "inventory")
    page.locator("#stock select").first.select_option("preparado")
    page.get_by_role("button", name="Cambiar etapa").first.click()
    expect(page.locator("#stock .chip").first).to_have_text("preparado")
    previous = store.dashboard()["capital"]
    retained_view(page, "capital")
    page.click("#manage")
    page.fill("#amount", "45")
    expect(page.locator("#preview")).to_contain_text("45,00")
    page.click("#cancelTrade")
    page.click("#capitalForm button")
    expect(page.locator("#scenarios")).to_contain_text("10.000,00")
    assert not page.locator("#simulation, #hypothesis, #lab").count()
    event = {
        "event_id": "test",
        "available_at": "2025-12-01T00:00:00Z",
        "observed_at": "2025-12-01T00:00:00Z",
        "buy_cost": 2000,
        "estimated_resale": 6000,
        "actual_resale": 3500,
        "actual_days": 2,
        "score": 99,
    }
    result = page.evaluate(
        """event => api("simulate", "POST", {events: [event], compare: true})""",
        event | {"sale_probability": 1.0, "fill_probability": 1.0},
    )
    assert len(result) == 4
    assert result["equilibrada"]["curve"]
    assert previous == store.dashboard()["capital"]
    page.reload()
    page.fill("#token", token)
    page.click("#login button")
    page.wait_for_selector("#desk")
    expect(page.locator("html")).to_have_attribute("data-theme", "light")
    expect(page.locator("#cards")).to_have_class("list")
    retained_view(page, "preferences")
    page.select_option("#appearance", "auto")
    page.emulate_media(color_scheme="dark")
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    assert not errors, errors
    page.close()
    print(
        "OK catálogo, galería, teclado, exportación, lectura, inventario, capital, simulador y preferencias",
        flush=True,
    )


def reconnect(browser, url, token):
    p = browser.new_page()
    p.set_default_timeout(9000)
    p.route(
        "**/*",
        lambda r: r.continue_() if r.request.url.startswith(url + "/") else r.abort(),
    )
    # Cut the first stream at a valid SSE frame. Same revision upon reopening.
    revision = p.request.get(
        url + "/api/dashboard", headers={"Authorization": "Bearer " + token}
    ).json()["health"]["revision"]
    p.route(
        "**/api/events",
        lambda r: r.fulfill(
            status=200, content_type="text/event-stream", body=f"data: {revision}\n\n"
        ),
        times=1,
    )
    calls = []
    p.on("request", lambda r: calls.append(r.url.split("?")[0].split("/")[-1]))
    p.goto(url)
    p.fill("#token", token)
    p.click("#login button")
    p.wait_for_selector("#desk")
    p.wait_for_timeout(3300)
    assert calls.count("events") == 2 and calls.count("dashboard") == 2, calls
    assert p.locator("#cards .offer").count() == 12
    p.route("**/api/statement", lambda r: r.fulfill(status=503, body="{}"), times=1)
    p.select_option("#period", "90")
    p.get_by_role("button", name="Reintentar").click()
    p.wait_for_selector("#chart .trace")
    p.click("#exit")
    expect(p.locator("#login")).to_be_visible()
    p.fill("#token", "incorrecto")
    p.click("#login button")
    expect(p.locator("#notice")).to_contain_text("Token inválido")
    assert token not in p.content()
    p.close()
    print("OK reconexión SSE, error, reintento y autenticación")


if __name__ == "__main__":
    rows = market()
    rows[0] = rows[0].model_copy(
        update={"image_url": "https://i.ebayimg.com/fixture.jpg"}
    )
    rows[-2] = rows[-2].model_copy(update={"category": "Sin clasificar"})
    rows[-1] = rows[-1].model_copy(
        update={
            "category": "Recambios de coches y furgonetas · Accesorios",
            "category_ids": ["12800", "10167", "10328"],
        }
    )
    with local_server(rows, lambda s: seed(s, rows)) as (b, url, t, store):
        with store.connection() as db:
            pagination.record(
                db,
                Search(query="prueba", platform="wallapop"),
                {
                    "offset": 0,
                    "step": 40,
                    "limit": 2000,
                    "total": 0,
                    "signature": "fixture",
                    "more": False,
                    "partial": True,
                    "ids": [r.external_id for r in rows[-2:]],
                },
                {},
                set(),
            )
        exercise(b, url, t, store)
        reconnect(b, url, t)

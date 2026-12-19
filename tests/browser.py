"""Optional local browser integration. Blocks outbound browser requests."""

import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from playwright.sync_api import expect, sync_playwright

from empire.adapters import Fixtures
from empire.storage import Store
from tests.prediction_demo import synthetic
from tests.test_engine import DEMO
from tests.ui_lab import retained_view


def exercise(browser, base, token, width):
    page = browser.new_page(viewport={"width": width, "height": 850})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route(
        "**/*",
        lambda route: (
            route.continue_()
            if route.request.url.startswith(base + "/")
            else route.abort()
        ),
    )
    page.goto(base)
    page.locator("#token").fill(token)

    def settings():
        if page.locator("#edit").is_visible():
            page.locator("#edit").click()
        else:
            page.evaluate("configureAt('fields')")

    with page.expect_response(base + "/api/events") as stream:
        page.locator("#login button").click()
    assert stream.value.status == 200
    assert stream.value.headers["content-type"].startswith("text/event-stream")
    assert token not in stream.value.url
    page.locator("#scan").click()
    expect(page.locator("article")).to_have_count(7)
    expect(page.locator("#alerts p")).to_have_count(1)
    expect(page.locator("article h3").first).to_have_text(
        "<img src=x onerror=alert(1)>"
    )
    expect(page.locator("img")).to_have_count(0)
    expect(page.locator("article a").first).to_have_attribute(
        "href", "https://es.wallapop.com/item/demo-0"
    )
    expect(page.locator("#alerts a")).to_have_attribute("rel", "noopener noreferrer")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.evaluate("go('opportunities')")
    page.locator("article").first.get_by_role("button", name="Ver historial").click()
    expect(page.locator("#timeline")).to_contain_text("disponible")
    page.locator("#close").click()
    page.evaluate("go('notifications')")
    expect(page.locator("#notices")).to_contain_text("Oportunidad")
    expect(page.locator("#notices")).to_contain_text("IC 95 %")
    page.evaluate("go('opportunities')")
    page.locator("article").first.get_by_role("button", name="Seguir anuncio").click()
    page.click("#showFilters")
    only_saved = page.locator("#criteria [name=favorite]")
    expect(page.locator(".offer").first.get_by_text("Quitar favorito")).to_be_visible()
    only_saved.check()
    expect(page.locator(".offer")).to_have_count(1)
    expect(page.locator(".offer")).to_contain_text("<img src=x onerror=alert(1)>")
    page.locator(".offer").get_by_role("button", name="Quitar favorito").click()
    expect(page.locator(".offer")).to_have_count(0)
    only_saved.uncheck()
    expect(page.locator(".offer")).to_have_count(7)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.evaluate("go('home')")
    page.locator("#toggle").click()
    expect(page.locator("#toggle")).to_have_text("Detener monitor")
    page.locator("#toggle").click()
    expect(page.locator("#toggle")).to_have_text("Iniciar monitor")
    for value, n in [("LEGO", 1), ("", 7)]:
        settings()
        page.locator("[name=categories]").fill(value)
        page.get_by_text("Guardar", exact=True).click()
        expect(page.locator("article")).to_have_count(n)
    page.evaluate("go('intelligence')")
    expect(page.locator("#analytics")).to_contain_text("Muestra local parcial")
    expect(page.locator("#analytics")).to_contain_text("sin probabilidad")
    page.evaluate("go('opportunities')")
    expect(page.locator("#cards .forecastData")).to_have_count(0)
    page.locator(".offer button.primary").nth(1).click()
    forecast = page.locator("#detailBody .forecastData")
    expect(forecast).to_contain_text("Datos insuficientes")
    page.keyboard.press("Escape")
    page.locator(".offer button.primary").first.click()
    expect(forecast).to_contain_text("IC 95 %")
    expect(page.locator("#analytics")).to_contain_text("Capital recuperable estimado")
    expect(page.locator("#analytics")).to_contain_text("Mejor compra individual")
    expect(forecast).to_contain_text("Mayor margen")
    expect(forecast.locator("meter").first).to_be_visible()
    page.keyboard.press("Escape")
    page.evaluate("go('system')")
    with page.expect_response(lambda response: "/api/dashboard?" in response.url):
        page.locator("#scan").click()
    expect(page.locator("#scan")).to_be_enabled()
    page.evaluate("go('opportunities')")
    page.locator('article[data-listing="demo-0"] button.primary').click()
    expect(forecast.locator("meter").first).to_be_visible()
    page.keyboard.press("Escape")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.evaluate("go('markets')")
    expect(page.locator("#sources")).to_contain_text("demo")
    expect(page.locator("#prospects")).to_contain_text("Consolas")
    settings()
    expect(page.locator("#fields [name=minimum]")).to_have_value("10")
    page.locator("#addSearch").click()
    page.locator("#searchRows [data-field=query]").last.fill("guitarra")
    page.locator("#addLimit").click()
    page.locator("#limitRows [data-field=category]").last.fill("Consolas")
    page.locator("#limitRows [data-field=maximum]").last.fill("119")
    page.locator("#alertPolicy [data-field=quiet_from]").fill("23")
    page.locator("#alertPolicy [data-field=hourly_limit]").fill("9")
    page.locator("#policy [data-field=browse_pages]").fill("3")
    page.locator("#policy [data-field=hurdle_bps]").fill("1.25")
    page.locator("#limitRows [data-field=allocation]").last.fill("250")
    page.locator("#policy [data-field=exploration]").fill("35")
    page.locator("#policy [data-field=ai_budget]").fill("2")
    page.get_by_text("Guardar", exact=True).click()
    expect(page.locator("article")).to_have_count(6)
    settings()
    expect(page.locator("#alertPolicy [data-field=quiet_from]")).to_have_value("23")
    expect(page.locator("#alertPolicy [data-field=hourly_limit]")).to_have_value("9")
    expect(page.locator("#policy [data-field=browse_pages]")).to_have_value("3")
    expect(page.locator("#policy [data-field=hurdle_bps]")).to_have_value("1.25")
    expect(page.locator("#limitRows [data-field=allocation]").last).to_have_value("250")
    expect(page.locator("#policy [data-field=exploration]")).to_have_value("35")
    expect(page.locator("#policy [data-field=ai_budget]")).to_have_value("2")
    page.locator("#limitRows button").click()
    page.get_by_text("Guardar", exact=True).click()
    expect(page.locator("article")).to_have_count(7)
    page.evaluate("go('opportunities')")
    page.locator("#watch").select_option(index=1)
    expect(page.locator("article")).to_have_count(1)
    page.locator("#watch").select_option(index=0)
    expect(page.locator("article")).to_have_count(7)
    settings()
    page.locator("#searchRows button").click()
    page.get_by_text("Guardar", exact=True).click()
    expect(page.locator("#settings")).not_to_be_visible()
    retained_view(page, "capital")
    page.locator("#manage").click()
    page.locator("#initial").fill("450")
    page.locator("#amount").fill("480")
    page.locator("#confirmTrade").click()
    expect(page.locator("#balances")).to_contain_text("450,00")
    expect(page.locator("#balances")).to_contain_text("480,00")
    retained_view(page, "capital")
    page.locator("#manage").click()
    page.locator("#amount").fill("10")
    page.locator("#confirmTrade").click()
    expect(page.locator("#rangeInfo")).to_contain_text("suspendidas")
    retained_view(page, "capital")
    page.locator("#manage").click()
    page.locator("#amount").fill("500")
    page.locator("#confirmTrade").click()
    expect(page.locator("#range")).to_contain_text("487,00")
    settings()
    for name, value in (
        ("reserve", "20"),
        ("other", "1"),
        ("min_profit", "90"),
        ("min_roi_bps", "12.34"),
    ):
        page.locator(f"#fields [name={name}]").fill(value)
    page.get_by_text("Guardar", exact=True).click()
    expect(page.locator("#range")).to_contain_text("466,00")
    page.evaluate("go('opportunities')")
    page.locator("#mode").select_option("opportunity")
    expect(page.locator("article")).to_have_count(0)
    settings()
    expect(page.locator("[name=min_roi_bps]")).to_have_value("12.34")
    for name in ("reserve", "other", "min_profit", "min_roi_bps"):
        page.locator(f"#fields [name={name}]").fill("0")
    page.get_by_text("Guardar", exact=True).click()
    expect(page.locator("article")).to_have_count(1)
    page.locator("#mode").select_option("all")
    expect(page.locator("article")).to_have_count(7)
    retained_view(page, "inventory")
    page.locator("#stockTitle").click()
    page.locator("#addTrade").click()
    page.locator("#unit").fill(f"manual-{width}")
    page.locator("#amount").fill("80")
    page.locator("#confirmTrade").click()
    expect(page.locator("#range")).to_contain_text("407,00")
    for label, amount, balance in (
        ("Gasto", "20", "400,00"),
        ("Vender", "120", "520,00"),
    ):
        page.get_by_role("button", name=label, exact=True).click()
        page.locator("#amount").fill(amount)
        page.locator("#confirmTrade").click()
        expect(page.locator("#balances").locator("strong").first).to_contain_text(
            balance
        )
    expect(page.locator("#stock")).to_contain_text("Beneficio 20,00")
    retained_view(page, "capital")
    expect(page.locator("#cashChart canvas")).to_be_visible()
    retained_view(page, "learning")
    expect(page.locator("#results")).to_contain_text("ROI")
    page.get_by_role("button", name="Evaluar candidato").click()
    expect(page.locator("#modelStatus")).to_contain_text("insuficientes")
    retained_view(page, "capital")
    page.locator("#capitalForm button").click()
    expect(page.locator("#scenarios")).to_contain_text("Brecha de utilidad")
    from tests.test_strategies import history

    assert not page.locator("#simulation, #replayForm, #lab").count()
    replay = page.evaluate('data => api("simulate", "POST", data)', history())
    assert replay["simulation"] and len(replay["results"]) == 4
    page.evaluate("go('opportunities')")
    for kind, expected in (("Descartar", "Reabrir"), ("Reabrir", "Descartar")):
        page.get_by_role("button", name=kind, exact=True).click()
        page.locator("#reason").fill("Revisión local")
        page.locator("#reasonForm button").last.click()
        expect(page.get_by_role("button", name=expected, exact=True)).to_be_visible()
    retained_view(page, "inventory")
    page.locator("#stock").get_by_role("button", name="Incidencia").first.click()
    page.locator("#incident").fill("Prueba local")
    page.locator("#confirmTrade").click()
    expect(page.locator("#stock")).to_contain_text("Prueba local")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if page.locator("#exit").is_visible():
        page.locator("#exit").click()
    else:
        page.locator("#menu").click()
        page.locator("#exitMobile").click()
    expect(page.locator("#replayResult")).to_have_count(0)
    expect(page.locator("#results")).to_be_empty()
    expect(page.locator("#notices")).to_be_empty()
    expect(page.locator("#favorites")).to_be_empty()
    expect(page.locator("#login")).to_be_visible()
    assert token not in page.content()
    assert page.evaluate("localStorage.length + sessionStorage.length") == 0
    assert not errors, errors
    page.close()
    print("OK", width, "px")


def run(directory):
    rows = json.loads(DEMO.read_text())
    rows[0]["title"] = "<img src=x onerror=alert(1)>"
    rows[0]["url"] = "https://es.wallapop.com/item/demo-0"
    fixture = directory / "demo.json"
    fixture.write_text(json.dumps(rows))
    with Store(directory / "db", initial_minimum=1000).connection() as db:
        synthetic(db, Fixtures(fixture)._read()[0])
    token = secrets.token_urlsafe(32)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    env = dict(
        os.environ,
        RESALE_OPENAI_KEY="",
        RESALE_EBAY_MODE="off",
        RESALE_TELEGRAM_ENABLED="0",
        RESALE_EBAY_CSV="",
        RESALE_WALLAPOP_JSON="",
        RESALE_TOKEN=token,
        RESALE_DB=str(directory / "db"),
        RESALE_FIXTURES=str(fixture),
    )
    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "empire.web:create_app",
            "--factory",
            "--port",
            str(port),
            "--no-access-log",
            "--no-proxy-headers",
        ],
        env=env,
    )
    try:
        with httpx.Client(trust_env=False) as client:
            for _ in range(100):
                try:
                    client.get(base + "/health").raise_for_status()
                    break
                except httpx.ConnectError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("Servidor no disponible")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            print("Chromium", browser.version)
            for width in (390, 1280):
                exercise(browser, base, token, width)
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=10)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp))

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

from tests.test_engine import DEMO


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
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator("article button").first.click()
    expect(page.locator("#timeline")).to_contain_text("disponible")
    page.locator("#close").click()
    page.locator("#toggle").click()
    expect(page.locator("#toggle")).to_have_text("Detener monitor")
    page.locator("#toggle").click()
    expect(page.locator("#toggle")).to_have_text("Iniciar monitor")
    for value, n in [("LEGO", 1), ("", 7)]:
        page.locator("#edit").click()
        page.locator("[name=categories]").fill(value)
        page.get_by_text("Guardar", exact=True).click()
        expect(page.locator("article")).to_have_count(n)
    page.locator("#exit").click()
    expect(page.locator("#login")).to_be_visible()
    assert token not in page.content()
    assert page.evaluate("localStorage.length + sessionStorage.length") == 0
    assert not errors, errors
    page.close()
    print("OK", width, "px")


def run(directory):
    rows = json.loads(DEMO.read_text())
    rows[0]["title"] = "<img src=x onerror=alert(1)>"
    fixture = directory / "demo.json"
    fixture.write_text(json.dumps(rows))
    token = secrets.token_urlsafe(32)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    env = dict(
        os.environ,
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

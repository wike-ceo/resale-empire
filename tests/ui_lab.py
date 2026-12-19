"""Loopback-only Chromium harness for equivalent catalogue measurements."""

import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from statistics import median

import httpx
from playwright.sync_api import sync_playwright

from empire.adapters import Fixtures
from empire.storage import Store
from tests.test_engine import DEMO


@contextmanager
def local_server(rows, seed=None):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        f = root / "input.json"
        f.write_text(json.dumps([i.model_dump(mode="json") for i in rows]))
        store = Store(root / "ui.db", initial_minimum=1000)
        if seed:
            seed(store)
        else:
            store.ingest(rows)
        token = secrets.token_urlsafe(34)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        env = {k: v for k, v in os.environ.items() if not k.startswith("RESALE_")}
        env.update(
            RESALE_TOKEN=token,
            RESALE_DB=str(store.path),
            RESALE_FIXTURES=str(f),
            RESALE_EBAY_MODE="off",
            RESALE_TELEGRAM_ENABLED="0",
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
                "--log-level",
                "warning",
            ],
            env=env,
        )
        try:
            with httpx.Client(trust_env=False) as client:
                for _ in range(100):
                    try:
                        client.get(url + "/health").raise_for_status()
                        break
                    except httpx.ConnectError:
                        time.sleep(0.1)
                else:
                    raise RuntimeError("Sin servidor local")
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
                yield browser, url, token, store
                browser.close()
        finally:
            server.terminate()
            server.wait(timeout=10)


def open_panel(browser, url, token, width=1280, height=900):
    page = browser.new_page(
        viewport={"width": width, "height": height}, reduced_motion="reduce"
    )
    page.set_default_timeout(6000)
    errors = []
    calls = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: calls.append(r.url))
    page.route(
        "**/*",
        lambda r: r.continue_() if r.request.url.startswith(url + "/") else r.abort(),
    )
    t = time.perf_counter()
    page.goto(url)
    page.locator("#token").fill(token)
    load = (time.perf_counter() - t) * 1000
    page.locator("#login button").click()
    page.wait_for_selector("#desk", state="visible")
    page.wait_for_function("document.querySelector('#cards')?.children.length>0")
    return page, errors, calls, load, 1000 * (time.perf_counter() - t)


def retained_view(page, key):
    """Exercise retained controls in the fixture, independently of navigation."""
    assert key in {"inventory", "capital", "ledger", "learning", "preferences"}
    assert not page.locator(f'[data-route="{key}"]').count()
    if key in {"inventory", "capital", "learning"} and not page.evaluate(
        "typeof renderInventory === 'function'"
    ):
        page.add_script_tag(url="/commercial.js")
    if key == "learning":
        page.add_script_tag(url="/performance.js")
        page.evaluate("renderCommercial(dashboard)")
    page.evaluate(
        """id => {
            for (const section of document.querySelectorAll(".view"))
                section.hidden = section.id !== id;
            if (id === "ledger") renderLedger(dashboard);
            if (id === "inventory") renderInventory(dashboard);
        }""",
        key,
    )
    page.wait_for_selector("#" + key, state="visible")


def performance():
    base = Fixtures(DEMO)._read()[0]
    rows = [
        base.model_copy(
            update={
                "external_id": f"id{i}",
                "title": f"Producto {i}",
                "model": f"M{i}",
                "sales": [],
            }
        )
        for i in range(1000)
    ]
    metrics = []
    with local_server(rows) as (browser, url, token, _):
        for _ in range(3):
            page, errors, calls, load, ready = open_panel(browser, url, token)
            count = len(calls)
            if page.locator("#rail").count():
                page.locator('#rail [data-route="opportunities"]').click()
            page.wait_for_timeout(300)
            samples = []
            for key in ["new", "score", "margin", "risk", "score"]:
                t = time.perf_counter()
                with page.expect_response(
                    lambda r: "/api/dashboard?" in r.url
                ) as received:
                    page.locator("#order").select_option(key)
                received.value.finished()
                page.evaluate(
                    "()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))"
                )
                samples.append(1000 * (time.perf_counter() - t))
            dev = page.context.new_cdp_session(page)
            dev.send("HeapProfiler.collectGarbage")
            heap = dev.send("Runtime.getHeapUsage")["usedSize"]
            assert not errors, errors
            metrics.append([load, ready, median(samples), heap, count, len(calls)])
            page.close()
    print(
        "median login ms / ready ms / reorder ms / JS retained bytes / requests until ready / total",
        [round(median(c), 2) for c in zip(*metrics, strict=True)],
    )
    print(
        "resources B",
        sum(
            p.stat().st_size
            for p in Path("empire/static").iterdir()
            if p.suffix in (".css", ".js", ".html")
        ),
    )


if __name__ == "__main__":
    performance()

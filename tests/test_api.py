import asyncio
import os
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from empire import catalog
from empire.web import create_app
from security import authorized, listing_url
from tests.test_engine import DEMO


class API(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))
        self.token = secrets.token_urlsafe(32)
        self.enterContext(
            patch.dict(
                os.environ,
                RESALE_OPENAI_KEY="",
                RESALE_EBAY_MODE="off",
                RESALE_TELEGRAM_ENABLED="0",
                RESALE_EBAY_CSV="",
                RESALE_WALLAPOP_JSON="",
                RESALE_TOKEN=self.token,
                RESALE_DB=str(Path(tmp) / "db"),
                RESALE_FIXTURES=str(DEMO),
            )
        )
        self.app = create_app()
        await self.enterAsyncContext(self.app.router.lifespan_context(self.app))
        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self.app), base_url="http://localhost"
            )
        )
        self.headers = {"Authorization": "Bearer " + self.token}

    async def test_auth_fail_closed(self):
        for verb, path in [
            ("GET", "dashboard"),
            ("GET", "events"),
            ("GET", "history/demo-1"),
            ("POST", "start"),
            ("POST", "stop"),
            ("POST", "scan"),
            ("PUT", "settings"),
        ]:
            result = await self.client.request(
                verb, "/api/" + path, params={"token": self.token}
            )
            self.assertEqual(result.status_code, 401)
            self.assertNotIn(self.token, result.text)
        self.assertFalse(authorized("Bearer " + " " * 40, " " * 40))
        os.environ["RESALE_TOKEN"] = ""
        with self.assertRaises(RuntimeError):
            create_app()

    async def test_origins_headers_and_invalid_inputs(self):
        self.client.headers.update(self.headers)
        self.assertEqual(
            (
                await self.client.post(
                    "/api/start", headers={"Origin": "http://evil.invalid"}
                )
            ).status_code,
            403,
        )
        self.assertEqual(
            (await self.client.get("/", headers={"host": "evil.invalid"})).status_code,
            400,
        )
        for payload in [
            {"minimum": 7, "maximum": 1},
            {"interval": 1},
            {"secret": self.token},
            {"budget": -50},
        ]:
            result = await self.client.put("/api/settings", json=payload)
            self.assertEqual(result.status_code, 422)
            self.assertNotIn(self.token, result.text)
            self.assertIn("loc", result.json()["error"])
            self.assertLessEqual(len(result.json()["error"]), 400)
        self.assertEqual(
            (await self.client.put("/api/settings", content="x" * 70000)).status_code,
            413,
        )
        home = await self.client.get("/")
        self.assertIn("frame-ancestors 'none'", home.headers["content-security-policy"])
        self.assertNotIn("access-control-allow-origin", home.headers)
        js = await self.client.get("/app.js")
        self.assertNotIn("innerHTML", js.text)
        self.assertNotIn("localStorage", js.text)

    async def test_dashboard_cache_scopes_queries_and_revisions(self):
        self.client.headers.update(self.headers)
        await self.client.post("/api/scan")
        monitor = self.app.state.monitor
        with (
            patch.object(catalog, "analyze", wraps=catalog.analyze) as analyze,
            patch.object(
                monitor.store, "dashboard", wraps=monitor.store.dashboard
            ) as build,
        ):
            url = "/api/dashboard"
            first, second = await asyncio.gather(
                self.client.get(url), self.client.get(url)
            )
            self.assertEqual(first.json()["rows"], second.json()["rows"])
            self.assertEqual(build.call_count, 1)
            self.assertEqual(build.call_args.args[1], 12)
            partial = (
                await self.client.get(url + "?rows_only=true&size=1&page=2")
            ).json()
            self.assertNotIn("summary", partial)
            self.assertEqual(
                partial["rows"][0]["item"], first.json()["rows"][1]["item"]
            )
            filtered = await self.client.get(url, params={"filters": '{"term":"LEGO"}'})
            self.assertLess(filtered.json()["total"], first.json()["total"])
            self.assertEqual(analyze.call_count, 1)
            self.assertEqual(build.call_count, 3)
            monitor.revision += 1
            self.assertEqual((await self.client.get(url)).status_code, 200)
            self.assertEqual(analyze.call_count, 2)

    async def test_authenticated_workflow(self):
        self.client.headers.update(self.headers)
        self.assertEqual((await self.client.post("/api/scan")).json()["count"], 7)
        data = await self.client.get("/api/dashboard")
        self.assertNotIn(self.token, data.text)
        self.assertEqual(len(data.json()["alerts"]), 1)
        cfg = data.json()["settings"]
        cfg["categories"] = ["LEGO"]
        self.assertEqual(
            (await self.client.put("/api/settings", json=cfg)).status_code, 200
        )
        self.assertEqual(
            len((await self.client.get("/api/dashboard")).json()["rows"]), 1
        )
        self.assertEqual(
            (await self.client.get("/api/history/demo-0")).json()[0]["price"], 12000
        )
        self.assertTrue((await self.client.post("/api/start")).json()["running"])
        self.assertFalse((await self.client.post("/api/stop")).json()["running"])

    async def test_ambiguous_destinations(self):
        for suffix in ["", "..", "%2f", "x?token=1", "x#anchor", "x/../../a", "a%00"]:
            with self.assertRaises(ValueError):
                listing_url("https://es.wallapop.com/item/" + suffix)

    async def test_no_diagnostic_leak(self):
        with patch.object(
            self.app.state.monitor.store,
            "dashboard",
            side_effect=RuntimeError(self.token),
        ):
            response = await self.client.get("/api/dashboard", headers=self.headers)
        self.assertEqual(response.status_code, 500)
        self.assertNotIn(self.token, response.text)
        self.assertEqual(response.headers["cache-control"], "no-store")

    async def test_authenticated_journal_and_paging(self):
        path = "/api/movements"
        body = {"kind": "available", "amount": 16000}
        request = {"revision": 0, "request_id": "cash", "action": body}
        self.assertEqual((await self.client.post(path, json=request)).status_code, 401)
        self.assertEqual((await self.client.get("/api/sales/demo-0")).status_code, 401)
        self.client.headers.update(self.headers)
        await self.client.post("/api/scan")
        for _ in range(2):
            self.assertEqual(
                (await self.client.post(path, json=request)).json()["revision"], 1
            )
        self.assertEqual(
            (
                await self.client.post(path, json=request | {"request_id": "stale"})
            ).status_code,
            409,
        )
        self.assertEqual(
            (await self.client.get("/api/dashboard?size=101")).status_code, 422
        )
        page = (await self.client.get("/api/dashboard?page=2&size=3")).json()
        self.assertEqual(page["limits"]["maximum"], 14700)
        self.assertEqual(len(page["rows"]), 3)
        self.assertEqual(
            len((await self.client.get("/api/sales/demo-0?size=2")).json()), 2
        )
        cfg = page["settings"] | {
            "min_profit": 7701,
            "min_roi_bps": 100,
            "other": 40,
            "reserve": 100,
        }
        await self.client.put("/api/settings", json=cfg)
        result = (await self.client.get("/api/dashboard?mode=opportunity")).json()
        self.assertEqual(result["limits"]["maximum"], 14560)
        self.assertEqual(result["total"], 0)
        self.assertEqual(result["settings"], cfg)

    async def test_auto_resume_after_shutdown_but_not_explicit_stop(self):
        first = create_app()
        async with first.router.lifespan_context(first):
            await first.state.monitor.start()
        self.assertFalse(first.state.monitor.status()["running"])
        second = create_app()
        async with second.router.lifespan_context(second):
            self.assertTrue(second.state.monitor.status()["running"])
            await second.state.monitor.stop()
        third = create_app()
        async with third.router.lifespan_context(third):
            self.assertFalse(third.state.monitor.status()["running"])

    async def test_explicit_telegram_config_with_fake_transport(self):
        events = []
        received = asyncio.Event()
        dummy = "999:" + secrets.token_urlsafe(16)

        def record(request):
            events.append(request)
            received.set()
            return httpx.Response(200, json={"ok": True})

        with (
            patch.dict(
                os.environ,
                RESALE_TELEGRAM_ENABLED="1",
                RESALE_BOT_TOKEN=dummy,
                RESALE_CHAT_ID="999",
            ),
            patch(
                "empire.web.httpx.AsyncHTTPTransport",
                return_value=httpx.MockTransport(record),
            ),
        ):
            app = create_app()
            async with app.router.lifespan_context(app):
                await app.state.monitor.scan()
                await asyncio.wait_for(received.wait(), timeout=3)
                self.assertEqual(len(events), 1)
                self.assertNotIn(dummy, str(app.state.monitor.store.dashboard()))
                self.assertNotIn(dummy, str(app.state.monitor.status()))

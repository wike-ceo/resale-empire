import os
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from empire.web import create_app
from security import authorized, listing_url
from tests.test_engine import DEMO


class API(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.token = secrets.token_urlsafe(32)
        self.enterContext(
            patch.dict(
                os.environ,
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

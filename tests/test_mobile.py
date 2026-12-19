"""Shared Android/web invariants, no device or outside service required."""

import tempfile
import unittest
from pathlib import Path

from empire.adapters import Fixtures
from empire.domain import Settings
from empire.finance import Conflict
from empire.panel import Filters, Step, change
from empire.storage import Store
from tests.test_capital import op
from tests.test_engine import DEMO


class Mobile(unittest.TestCase):
    def setUp(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))) / "mobile.db"
        self.store = Store(path)
        self.store.ingest(Fixtures(DEMO)._read())

    def test_settings_conflict(self):
        first = self.store.dashboard()
        self.assertEqual(first["mobile_version"], 1)
        settings = Settings(**first["settings"])
        self.store.configure(
            settings.model_copy(update={"minimum": 855}), first["settings_digest"]
        )
        with self.assertRaises(Conflict):
            self.store.configure(settings, first["settings_digest"])
        self.assertEqual(self.store.dashboard()["settings"]["minimum"], 855)

    def test_stage_and_review(self):
        item = self.store.dashboard()["rows"][0]["item"]["external_id"]
        self.store.movement(op(0, "buy", 100, item))
        board = self.store.dashboard(filters=Filters(unreviewed=True))
        self.assertNotIn(item, [r["item"]["external_id"] for r in board["rows"]])
        step = board["inventory"][0]["step_id"]
        cmd = Step(item=item, stage="en tránsito", revision=1, previous=step)
        with self.store.connection() as db:
            change(db, cmd)
        with self.store.connection() as db, self.assertRaises(Conflict):
            change(db, cmd)
        self.assertEqual(self.store.dashboard()["inventory"][0]["stage"], "en tránsito")


class MobileWire(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import os
        import secrets
        from unittest.mock import patch

        import httpx

        from empire.web import create_app

        self.path = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))) / "mobile.db"
        owner, feed = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        self.enterContext(
            patch.dict(
                os.environ,
                RESALE_DB=str(self.path),
                RESALE_TOKEN=owner,
                RESALE_FEED_TOKEN=feed,
                RESALE_EBAY_MODE="off",
                RESALE_WALLAPOP_JSON="",
                RESALE_EBAY_CSV="",
                RESALE_TELEGRAM_ENABLED="0",
                RESALE_OPENAI_KEY="",
                RESALE_FIXTURES=str(DEMO),
            )
        )
        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=create_app()),
                base_url="http://localhost/api/",
            )
        )
        self.feed = {"Authorization": "Bearer " + feed}
        self.client.headers["Authorization"] = "Bearer " + owner
        self.operation = op(0, "available", 12345).model_dump(mode="json")

    async def test_scope_and_book(self):
        info = (await self.client.get("notifications")).json()
        self.assertEqual(info["scope"], "owner")
        self.assertEqual(info["book"], Store(self.path).book)
        self.assertNotEqual(info["book"], Store(self.path.with_name("another.db")).book)
        self.assertEqual(info["high_water"], 0)
        feed = (await self.client.get("notifications", headers=self.feed)).json()
        self.assertEqual(feed["scope"], "feed")
        self.assertEqual(feed["book"], info["book"])
        for path in ["movements", "movements/check"]:
            self.assertEqual(
                (
                    await self.client.post(path, json=self.operation, headers=self.feed)
                ).status_code,
                401,
            )
            self.assertEqual(
                (
                    await self.client.post(
                        path, json=self.operation, headers={"X-Resale-Book": "foreign"}
                    )
                ).status_code,
                412,
            )
        self.assertEqual(
            (await self.client.get("dashboard")).json()["capital"]["revision"], 0
        )

    async def test_two_devices_and_missing_ack(self):
        import asyncio

        self.client.headers["X-Resale-Book"] = Store(self.path).book

        async def send(body):
            return await self.client.post("movements", json=body)

        async def receipt(body):
            return await self.client.post("movements/check", json=body)

        self.assertFalse((await receipt(self.operation)).json()["committed"])
        a, b = await asyncio.gather(send(self.operation), send(self.operation))
        self.assertEqual(a.json(), b.json())
        self.assertEqual(a.json()["revision"], 1)
        self.assertEqual(a.json()["request_id"], self.operation["request_id"])
        self.assertTrue((await receipt(self.operation)).json()["committed"])
        self.assertEqual(
            (await send(dict(self.operation, request_id="different"))).status_code, 409
        )
        self.assertEqual(
            (await receipt(dict(self.operation, revision=1))).status_code, 409
        )
        self.assertEqual(
            (await self.client.get("dashboard")).json()["capital"]["revision"], 1
        )

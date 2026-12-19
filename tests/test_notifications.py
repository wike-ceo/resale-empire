"""Simulated channels only. Real transactions are confined to disposable local SQLite."""

import asyncio
import os
import secrets
import sqlite3
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx

from empire import alerts, dispatch, maintenance
from empire.adapters import Fixtures, Telegram
from empire.domain import Settings, State
from empire.finance import Movement
from empire.monitor import Monitor
from empire.storage import Store
from empire.web import create_app
from tests.test_capital import op
from tests.test_engine import DEMO


class Events(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        self.store = Store(self.home / "events")
        self.store.queue_enabled = True
        self.item = Fixtures(DEMO)._read()[0]

    def test_notice_failure_rolls_back_whole_batch(self):
        with self.store.connection() as db:
            db.execute(
                "CREATE TRIGGER stop_notice BEFORE INSERT ON notice BEGIN SELECT RAISE(FAIL,'test'); END;"
            )
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.ingest([self.item])
        self.assertEqual(self.store.dashboard()["total"], 0)
        self.assertEqual(self.store.notices()["items"], [])
        self.assertEqual(self.store.dashboard()["alert_count"], 0)

    def test_claim_concurrency_restart_and_late_receipt(self):
        self.store.ingest([self.item])
        with ThreadPoolExecutor(5) as pool:
            jobs = [
                r for r in pool.map(lambda _: self.store.pending(True), range(5)) if r
            ]
        self.assertEqual(len(jobs), 1)
        seq, _, _, _, lease = jobs[0][0]
        reopened = Store(self.store.path)
        self.assertFalse(reopened.pending(True))
        with reopened.connection() as db:
            db.execute("UPDATE outbox SET expires=0")
        *_, new_lease = reopened.pending(True)[0]
        self.assertNotEqual(lease, new_lease)
        reopened.delivered(seq, 1, "sent", lease, receipt=7)
        self.assertEqual(reopened.dashboard()["queue"], {"pending": 1})
        reopened.delivered(seq, 2, "sent", new_lease, receipt=8)
        row = reopened.notices()["items"][0]
        self.assertEqual(row["receipt"], 8)
        self.assertEqual(row["attempts"], 2)
        self.assertEqual(row["status"], "sent")

    def test_only_one_new_low_survives_silence(self):
        for price in (12000, 11900, 11700):
            self.item.price = price
            self.store.ingest([self.item])
        self.assertEqual(
            self.store.dashboard()["queue"], {"pending": 1, "cancelled": 2}
        )
        self.assertEqual(self.store.pending()[0][0], 3)
        self.store.movement(op(0, "buy", 11700, self.item.external_id))
        self.assertFalse(self.store.pending())

    def test_failed_crashes_still_consume_attempt_budget(self):
        self.store.ingest([self.item])
        for i in range(5):
            self.assertEqual(self.store.pending(True)[0][1], i)
            with self.store.connection() as db:
                db.execute("UPDATE outbox SET expires=0")
        _, count, message, status, _ = Store(self.store.path).pending(True)[0]
        self.assertEqual((count, message, status), (5, None, "failed"))

    def test_strategy_target_is_not_a_comparable_for_depreciation(self):
        self.store.configure(Settings(depreciation_pct=1))
        self.store.ingest([self.item])
        self.store.movement(
            Movement(
                request_id="buy",
                revision=0,
                action={
                    "kind": "buy",
                    "item": self.item.external_id,
                    "amount": 11500,
                    "prediction": 1,
                    "strategy": "margen",
                },
            )
        )
        self.store.ingest([self.item])
        self.assertEqual(
            [x["kind"] for x in self.store.notices()["items"]], ["opportunity"]
        )

    def test_probability_evidence_and_alert_retention(self):
        from tests.prediction_demo import synthetic

        with self.store.connection() as db:
            synthetic(db, self.item)
        self.store.ingest([self.item])
        body = self.store.notices()["items"][0]["body"]
        self.assertTrue(0 < body["p7"]["probability"] < 1)
        self.assertIn("IC 95 %", self.store.pending()[0][2][1])
        self.store.favorite(alerts.Favorite(item=self.item.external_id, enabled=True))
        self.item.state = State.RESERVED
        self.store.ingest([self.item])
        with self.store.connection() as db:
            db.execute("UPDATE notice SET stamp=0")
            db.execute("UPDATE outbox SET status='failed' WHERE seq<0")
        self.store.configure(Settings(retention=1))
        self.assertEqual(
            [x["kind"] for x in self.store.notices()["items"]], ["opportunity"]
        )

    def test_quiet_wrap_priority_and_budget(self):
        cfg = Settings(quiet_from=22, quiet_until=6, hourly_limit=1)
        self.store.configure(cfg)
        self.store.ingest([self.item])

        def at(hour):
            return datetime(2026, 1, 1, hour, tzinfo=UTC).timestamp()

        self.assertEqual(
            [dispatch.quiet(cfg, at(h)) for h in [0, 5, 6, 21, 22]],
            [True, True, False, False, True],
        )
        with patch("empire.dispatch.time.time", return_value=at(23)):
            self.assertFalse(self.store.pending(True))
            self.store.configure(
                cfg.model_copy(update={"bypass_critical": True, "critical_score": 1})
            )
            seq, _, _, _, lease = self.store.pending(True)[0]
            self.store.delivered(seq, 1, "pending", lease)
        with patch("empire.dispatch.time.time", return_value=at(23) + 30):
            self.assertFalse(Store(self.store.path).pending(True))
        with patch("empire.dispatch.time.time", return_value=at(23) + 3601):
            self.assertTrue(Store(self.store.path).pending(True))

    def test_favorite_changes_dedup_removal_and_cursors(self):
        self.store.configure(Settings(min_profit=1000000))
        self.store.ingest([self.item])
        for _ in range(2):
            self.store.favorite(
                alerts.Favorite(item=self.item.external_id, enabled=True)
            )
        self.assertEqual(len(Store(self.store.path).dashboard()["favorites"]), 1)
        self.item.price -= 250
        for _ in range(3):
            self.store.ingest([self.item])
        self.item.price -= 300
        self.store.ingest([self.item])
        self.assertEqual(len(self.store.notices()["items"]), 1)
        self.item.state = State.RESERVED
        self.store.ingest([self.item])
        page = self.store.notices(size=1)
        self.assertTrue(page["more"])
        first = page["items"][0]
        self.assertEqual(first["kind"], "price")
        self.assertEqual(first["body"]["previous_price"], 12000)
        last = self.store.notices(page["cursor"])
        self.assertFalse(last["more"])
        self.assertEqual(last["items"][0]["kind"], "favorite")
        self.assertEqual(first, self.store.notices(before=last["cursor"])["items"][0])
        self.store.favorite(alerts.Favorite(item=self.item.external_id, enabled=False))
        self.assertEqual(self.store.dashboard()["queue"], {"cancelled": 2})

    def test_market_and_depreciation_crossings(self):
        self.store.configure(Settings(telegram_inventory=True))
        self.store.ingest([self.item])
        self.store.movement(
            Movement(
                request_id="buy",
                revision=0,
                action={
                    "kind": "buy",
                    "item": self.item.external_id,
                    "amount": 11500,
                    "prediction": 1,
                },
            )
        )
        self.item.sales = [
            self.item.sales[0].model_copy(
                update={"sale_id": f"sale{i}", "amount": 15000}
            )
            for i in range(10)
        ]
        for _ in range(3):
            self.store.ingest([self.item])
        rows = self.store.notices()["items"]
        self.assertCountEqual(
            [e["kind"] for e in rows], ["opportunity", "market", "depreciation"]
        )
        self.assertEqual(
            self.store.pending()[0][0],
            -next(e["id"] for e in rows if e["kind"] == "depreciation"),
        )
        self.assertEqual(self.store.dashboard()["capital"]["revision"], 1)

    def test_inventory_remains_local_by_default(self):
        self.store.movement(op(0, "buy", 10000, "manual"))
        with self.store.connection() as db:
            db.execute(
                "UPDATE inventory SET bought=?",
                ((datetime.now(UTC) - timedelta(days=45)).isoformat(),),
            )
        self.assertEqual(self.store.heartbeat(), 1)
        self.assertIsNone(self.store.notices()["items"][0]["status"])
        self.assertFalse(self.store.pending())

    def test_old_stock_without_feed_and_restore(self):
        self.store.configure(Settings(telegram_inventory=True))
        self.store.movement(op(0, "buy", 10000, "manual"))
        with self.store.connection() as db:
            db.execute(
                "UPDATE inventory SET bought=?",
                ((datetime.now(UTC) - timedelta(days=45)).isoformat(),),
            )
        self.assertEqual(self.store.heartbeat(), 1)
        self.assertEqual(self.store.heartbeat(), 0)
        self.assertEqual(self.store.notices()["items"][0]["kind"], "aging")
        self.store.desired(True)
        maintenance.copy_database(self.store.path, self.home / "restored", restore=True)
        copy = Store(self.home / "restored")
        self.assertFalse(copy.desired())
        self.assertFalse(copy.pending())
        self.assertEqual(copy.notices()["items"][0]["status"], "cancelled")
        self.store.movement(op(1, "sell", 11000, "manual"))
        self.assertFalse(self.store.pending())

    def test_repeated_opportunity_is_one_event_and_no_fabricated_forecast(self):
        self.store.ingest([self.item])
        self.store.favorite(alerts.Favorite(item=self.item.external_id, enabled=True))
        self.item.price -= 400
        for _ in range(2):
            self.store.ingest([self.item])
        orig, drop = self.store.notices()["items"]
        self.assertEqual(drop["kind"], "price")
        self.assertEqual(orig["body"]["price"], 12000)
        self.assertIsNone(drop["body"]["p7"])
        self.assertIsNone(drop["body"]["p30"])
        self.assertEqual(drop["body"]["cost"], 12900)
        self.assertEqual(drop["priority"], sum(drop["body"]["weights"].values()))
        self.assertGreater(drop["priority"], orig["priority"])
        self.assertNotIn("Venta a 30", self.store.pending()[0][2][1])


class Delivery(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        self.store = Store(self.home / "db")
        self.source = Fixtures(DEMO)
        self.item = self.source._read()[0]

    def telegram(self, reply):
        return Monitor(
            self.store,
            self.source,
            Telegram("123:test", "123", httpx.MockTransport(reply)),
        )

    async def test_rate_limit_restart_and_acceptance(self):
        m = self.telegram(
            lambda _: httpx.Response(429, json={"parameters": {"retry_after": 95}})
        )
        now = time.time()
        with self.assertLogs("empire.monitor"):
            await m.scan()
        old = self.store.dashboard()
        self.assertGreaterEqual(old["service"]["retry_after"], now + 95)
        self.assertEqual(old["queue"], {"pending": 1})
        self.store = Store(self.store.path)
        retry = self.telegram(
            lambda _: httpx.Response(
                200, json={"ok": True, "result": {"message_id": 44}}
            )
        )
        await retry.flush()
        self.assertEqual(self.store.notices()["items"][0]["attempts"], 1)
        with patch("empire.dispatch.time.time", return_value=now + 100):
            await retry.flush()
        delivered = self.store.notices()["items"][0]
        self.assertEqual((delivered["attempts"], delivered["receipt"]), (2, 44))

    async def test_bad_destination_does_not_retry_or_expose_token(self):
        m = self.telegram(
            lambda _: httpx.Response(403, json={"description": "private text"})
        )
        with self.assertLogs("empire.monitor") as logs:
            await m.scan()
        self.assertNotIn("123:test", str(logs.output))
        self.assertNotIn("private text", str(logs.output))
        self.assertEqual(self.store.dashboard()["queue"], {"failed": 1})
        self.assertFalse(self.store.pending())

    async def test_slow_notification_does_not_hold_scan_lock(self):
        entered = asyncio.Event()
        release = asyncio.Event()

        async def hold(*_):
            entered.set()
            await release.wait()

        client = AsyncMock()
        client.send.side_effect = hold
        m = Monitor(self.store, self.source, client)
        m.worker = asyncio.create_task(m.delivery_worker())
        try:
            await asyncio.wait_for(m.scan(), 3)
            await asyncio.wait_for(entered.wait(), 3)
            self.assertFalse(m.lock.locked())
            self.assertTrue(await asyncio.wait_for(m.scan(), 3))
            self.assertEqual(client.send.await_count, 1)
            release.set()
            for _ in range(100):
                if not m.delivery_lock.locked():
                    break
                await asyncio.sleep(0.01)
            self.assertEqual(self.store.dashboard()["queue"], {"sent": 1})
        finally:
            m.worker.cancel()
            await asyncio.gather(m.worker, return_exceptions=True)

    async def test_watchdog_recovers_interrupted_scheduler(self):
        m = Monitor(self.store, self.source)
        await m.start()
        m.task.cancel()
        await asyncio.gather(m.task, return_exceptions=True)
        self.assertFalse(m.status()["running"])
        m.worker = asyncio.create_task(m.delivery_worker())
        try:
            for _ in range(100):
                if m.status()["running"] and m.last_success:
                    break
                await asyncio.sleep(0.02)
            self.assertTrue(m.status()["running"])
            self.assertIsNotNone(m.last_success)
        finally:
            m.worker.cancel()
            await asyncio.gather(m.worker, return_exceptions=True)
            await m.stop()
        self.assertFalse(self.store.desired())

    async def test_authenticated_android_feed_and_preferences(self):
        token = secrets.token_urlsafe(34)
        reader = secrets.token_urlsafe(34)
        with patch.dict(
            os.environ,
            RESALE_TOKEN=token,
            RESALE_FEED_TOKEN=reader,
            RESALE_DB=str(self.store.path),
            RESALE_TELEGRAM_ENABLED="0",
            RESALE_EBAY_MODE="off",
            RESALE_OPENAI_KEY="",
            RESALE_EBAY_CSV="",
            RESALE_WALLAPOP_JSON="",
            RESALE_FIXTURES=str(DEMO),
        ):
            app = create_app()
            async with (
                app.router.lifespan_context(app),
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app),
                    base_url="http://localhost/api/",
                ) as c,
            ):
                self.assertEqual((await c.get("notifications")).status_code, 401)
                self.assertEqual((await c.put("favorites", json={})).status_code, 401)
                c.headers.update({"Authorization": "Bearer " + reader})
                self.assertEqual((await c.get("notifications")).status_code, 200)
                self.assertEqual((await c.get("dashboard")).status_code, 401)
                self.assertEqual((await c.post("scan")).status_code, 401)
                self.assertEqual((await c.put("favorites", json={})).status_code, 401)
                c.headers.update({"Authorization": "Bearer " + token})
                await c.post("scan")
                event = (await c.get("notifications?after=0&size=1")).json()
                self.assertEqual(event["version"], 1)
                self.assertEqual(len(event["items"]), 1)
                self.assertFalse(
                    (await c.get(f"notifications?after={event['cursor']}")).json()[
                        "items"
                    ]
                )
                for args in (
                    "size=101",
                    "after=-1",
                    "before=3&after=2",
                    "before=9999999999999999999999",
                ):
                    self.assertEqual(
                        (await c.get("notifications?" + args)).status_code, 422
                    )
                for bad in (
                    {"item": "missing", "enabled": True},
                    {"item": "demo-0", "enabled": 1},
                    {"item": "x/y", "enabled": True},
                ):
                    self.assertIn(
                        (await c.put("favorites", json=bad)).status_code, (409, 422)
                    )
                self.assertEqual(
                    (
                        await c.put(
                            "favorites", json={"item": "demo-0", "enabled": True}
                        )
                    ).status_code,
                    200,
                )
                self.assertEqual(
                    (await c.put("settings", json={"quiet_from": 24})).status_code, 422
                )
                self.assertEqual(
                    (await c.put("settings", json={"hourly_limit": 0})).status_code, 422
                )
                data = (await c.get("dashboard")).json()
                self.assertTrue(data["health"]["worker"])
                self.assertNotIn(reader, str(data))
                self.assertEqual(data["favorites"][0]["item"], "demo-0")

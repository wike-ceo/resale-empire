import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
from pydantic import ValidationError

from empire.adapters import Fixtures, Telegram
from empire.domain import Listing, Settings, State, evaluate
from empire.monitor import Monitor
from empire.storage import Store

DEMO = Path(__file__).resolve().parents[1] / "fixtures/demo.json"


class Valuation(unittest.TestCase):
    def setUp(self):
        self.offer = Fixtures(DEMO)._read()[0]

    def test_commercial(self):
        value = evaluate(self.offer, Settings())
        self.assertEqual(
            (value["estimate"], value["cost"], value["margin"], value["roi"]),
            (21000, 13300, 7700, 57.89),
        )
        self.assertTrue(value["opportunity"])
        for cfg in [
            Settings(budget=13299),
            Settings(repair=8000),
            Settings(min_score=99),
            Settings(risk_words=["PORTÁTIL"]),
            Settings(categories=["LEGO"]),
            Settings(states=[State.SOLD]),
            Settings(query="ps5"),
            Settings(maximum=9999),
        ]:
            self.assertFalse(evaluate(self.offer, cfg)["opportunity"])
        self.assertTrue(
            evaluate(self.offer, Settings(categories=["consolas"], query="PORTÁTIL"))[
                "matches"
            ]
        )

    def test_no_invented_data(self):
        for sales in [
            [],
            self.offer.sales[:2],
            [
                *self.offer.sales[:2],
                self.offer.sales[2].model_copy(update={"amount": 99000}),
            ],
        ]:
            result = evaluate(
                self.offer.model_copy(update={"sales": sales}), Settings(min_score=0)
            )
            self.assertFalse(result["opportunity"])
            self.assertEqual(result["confidence"], "baja")
            if not sales:
                self.assertIsNone(result["estimate"])
                self.assertIsNone(result["roi"])
                self.assertIsNone(result["margin"])
        no_days = [sale.model_copy(update={"days": None}) for sale in self.offer.sales]
        value = evaluate(
            self.offer.model_copy(update={"sales": no_days}),
            Settings(
                weights={
                    "margin": 0,
                    "quality": 0,
                    "safety": 0,
                    "capital": 0,
                    "turnover": 1,
                }
            ),
        )
        self.assertEqual(value["score"], 0)
        self.assertTrue(value["missing"])

    def test_schema(self):
        for invalid in [{"price": v} for v in (0, -1, None, True, "12", 1.3)] + [
            {"currency": "USD"},
            {"external_id": "a');alert(1)"},
            {"photo": "https://evil.invalid"},
            {"state": "unknown"},
            {"sale_price": 500},
            {"title": " "},
            {"url": "javascript:alert()"},
            {"updated": "2025-01-01T10:00:00Z"},
            {"sales": [self.offer.sales[0]] * 3},
        ]:
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                Listing.model_validate(self.offer.model_dump() | invalid)
        raw = self.offer.model_dump()
        del raw["price"]
        with self.assertRaises(ValidationError):
            Listing.model_validate(raw)


class Persistence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.db = Store(Path(tmp.name) / "test.sqlite3")
        self.items = Fixtures(DEMO)._read()

    def test_flow_and_restart(self):
        self.assertEqual(len(self.db.ingest(self.items)), 1)
        db = Store(self.db.path)
        self.assertEqual(db.ingest(self.items), [])
        self.assertEqual(len(db.dashboard()["rows"]), 7)
        self.assertEqual(db.dashboard()["alerts"][0]["margin"], 7700)
        self.assertEqual(len(db.history("demo-0")), 2)
        self.items[0].price -= 100
        self.assertEqual(len(db.ingest(self.items)), 1)
        self.assertEqual(
            [r["price"] for r in db.history("demo-0")], [11900, 12000, 12000]
        )
        self.assertEqual(db.history("' OR 1=1 --"), [])

    def test_states_and_absence(self):
        self.db.ingest(self.items)
        self.db.ingest([])
        rows = {
            r["item"]["external_id"]: r["item"] for r in self.db.dashboard()["rows"]
        }
        self.assertEqual(rows["demo-0"]["state"], State.UNKNOWN)
        self.assertEqual(rows["demo-1"]["state"], State.UNKNOWN)
        self.assertEqual(rows["demo-4"]["state"], State.SOLD)
        self.assertEqual(rows["demo-4"]["sale_price"], 5700)
        self.assertEqual(rows["demo-5"]["state"], State.WITHDRAWN)
        self.assertFalse(self.db.history("demo-0")[0]["present"])
        self.assertEqual(self.db.ingest(self.items), [])
        self.assertTrue(self.db.history("demo-0")[0]["present"])

    def test_atomicity(self):
        self.db.ingest(self.items)
        with self.assertRaises(ValueError):
            self.db.ingest([self.items[0]] * 2)
        self.assertEqual(len(self.db.history("demo-0")), 1)
        self.db.configure(Settings(budget=100))
        self.assertEqual(Store(self.db.path).dashboard()["settings"]["budget"], 100)


class Scheduler(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name) / "demo.sqlite3")
        self.source = AsyncMock()
        self.monitor = Monitor(self.store, self.source)
        self.addAsyncCleanup(self.monitor.stop)

    async def test_failure_empty_and_retry(self):
        self.source.fetch.return_value = await Fixtures(DEMO).fetch()
        await self.monitor.scan()
        self.source.fetch.side_effect = ConnectionError("private")
        with (
            patch("empire.monitor.asyncio.sleep", new_callable=AsyncMock) as sleep,
            self.assertLogs("empire.monitor") as logs,
        ):
            await self.monitor.scan()
        self.assertEqual([args.args[0] for args in sleep.await_args_list], [0.25, 0.5])
        self.assertNotIn("private", str(logs.output))
        self.assertEqual(self.monitor.error, "red")
        self.assertEqual(self.monitor.count, 7)
        self.assertEqual(len(self.store.history("demo-0")), 1)
        self.source.fetch.side_effect = None
        self.source.fetch.return_value = []
        await self.monitor.scan()
        self.assertEqual(self.monitor.count, 0)
        self.assertIsNone(self.monitor.error)

    async def test_cancellation_and_no_overlap(self):
        ready = asyncio.Event()

        async def stalled():
            ready.set()
            await asyncio.Event().wait()

        self.source.fetch.side_effect = stalled
        await asyncio.gather(self.monitor.start(), self.monitor.start())
        await asyncio.wait_for(ready.wait(), 1)
        self.assertFalse(await self.monitor.scan())
        await asyncio.wait_for(self.monitor.stop(), 1)
        self.assertFalse(self.monitor.status()["running"])
        self.source.fetch.assert_awaited_once()

    async def test_telegram_mock_only(self):
        requests = []

        def reply(request):
            requests.append(json.loads(request.content))
            return httpx.Response(200, json={"ok": True})

        transport = httpx.MockTransport(reply)
        self.monitor.notifier = Telegram("123:dummy", "123", transport)
        items = await Fixtures(DEMO).fetch()
        items[0].title = "<script>$(cmd)</script>"
        self.source.fetch.return_value = items
        await self.monitor.scan()
        await self.monitor.scan()
        self.assertEqual(len(requests), 1)
        self.assertIn(items[0].title, requests[0]["text"])
        self.assertNotIn("parse_mode", requests[0])
        self.assertTrue(requests[0]["link_preview_options"]["is_disabled"])
        self.assertIsNone(self.monitor.error)

    async def test_delivery_failure_keeps_alert(self):
        notifier = AsyncMock()
        notifier.send.side_effect = RuntimeError("private")
        self.monitor.notifier = notifier
        self.source.fetch.return_value = await Fixtures(DEMO).fetch()
        with self.assertLogs("empire.monitor") as logs:
            await self.monitor.scan()
        self.assertEqual(len(self.store.dashboard()["alerts"]), 1)
        self.assertNotIn("private", str(logs.output))
        self.assertEqual(self.monitor.error, "notificación")

    async def test_invalid_snapshot_preserves_data(self):
        items = await Fixtures(DEMO).fetch()
        self.store.ingest(items)
        bad = self.store.path.with_suffix(".json")
        bad.write_text('[{"external_id":"a"}]')
        self.monitor.source = Fixtures(bad)
        with self.assertLogs("empire.monitor"):
            await self.monitor.scan()
        self.assertEqual(self.monitor.error, "datos de origen")
        self.assertEqual(len(self.store.history("demo-0")), 1)
        self.assertEqual(self.store.history("demo-0")[0]["state"], State.AVAILABLE)

    async def test_background_scans_and_stop(self):
        self.source.fetch.return_value = await Fixtures(DEMO).fetch()
        await self.monitor.configure(Settings(interval=5))
        ready = asyncio.Event()
        loop = asyncio.get_running_loop()
        ingest = self.store.ingest

        def observe(items):
            result = ingest(items)
            if len(self.store.history("demo-0")) >= 2:
                loop.call_soon_threadsafe(ready.set)
            return result

        with patch.object(self.store, "ingest", side_effect=observe):
            await self.monitor.start()
            await asyncio.wait_for(ready.wait(), 9)
            await self.monitor.stop()
        self.assertEqual(len(self.store.dashboard()["alerts"]), 1)
        self.assertFalse(self.monitor.status()["running"])

    async def test_transaction_rollback(self):
        import sqlite3

        with self.store.connection() as conn:
            conn.execute("""CREATE TRIGGER reject_insert BEFORE INSERT ON observations
                WHEN NEW.id='demo-1' BEGIN SELECT RAISE(FAIL,'test'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.ingest(await Fixtures(DEMO).fetch())
        self.assertEqual(self.store.dashboard()["rows"], [])
        self.assertEqual(self.store.dashboard()["alerts"], [])
        self.assertEqual(self.store.history("demo-0"), [])

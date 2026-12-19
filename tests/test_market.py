import json
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch

from empire.adapters import Fixtures
from empire.domain import Settings, evaluate
from empire.maintenance import import_sales
from empire.market import normalize
from empire.monitor import Monitor
from empire.sources import Combined, EbayExport, WallapopExport
from empire.storage import Store
from tests.test_capital import op
from tests.test_engine import DEMO


class Pricing(unittest.TestCase):
    def setUp(self):
        self.item = Fixtures(DEMO)._read()[0]

    def value(self, **changes):
        return evaluate(self.item.model_copy(update=changes), Settings(min_score=0))

    def test_bait(self):
        for phrase in (
            "PREGUNTAR PRECIO",
            "precio por privado",
            "precio simbólico",
            "precio por pieza",
        ):
            with self.subTest(phrase=phrase):
                result = self.value(description=phrase, price=1)
                self.assertEqual(result["price_status"], "señuelo")
                self.assertIsNone(result["margin"])
                self.assertFalse(result["opportunity"])
        for price in (1, 100, 12300):
            self.assertEqual(
                self.value(price=price, price_confirmed=False)["price_status"],
                "sospechoso",
            )
            self.assertTrue(
                self.value(price=price, price_confirmed=True)["opportunity"]
            )
        self.assertEqual(
            self.value(price_confirmed=False)["price_status"], "no confirmado"
        )
        self.assertFalse(self.value(title="Escucho ofertas")["opportunity"])
        self.assertEqual(
            self.value(price=100, description="Escucho ofertas")["price_status"],
            "sospechoso",
        )

    def test_evidence(self):
        self.assertEqual(self.value()["confidence"], "simulada")
        self.assertEqual(self.value()["days_mean"], 8)
        self.assertEqual(self.value()["daily"], 962.5)
        for reason in ("réplica", "No funciona", "Solo Bizum", "falso"):
            self.assertTrue(self.value(description=reason)["risk"])
            self.assertFalse(self.value(description=reason)["opportunity"])
        for change in ({"verified": False}, {"days": None}, {"days": 200}):
            sales = [s.model_copy(update=change) for s in self.item.sales]
            self.assertFalse(self.value(sales=sales)["opportunity"])
        self.assertFalse(evaluate(self.item, Settings(), supply=5)["opportunity"])
        self.assertEqual(normalize(" X-PHÓNE  7"), "x phone 7")


class DataFlows(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        self.store = Store(self.home / "data.db")
        self.demo = Fixtures(DEMO)._read()[0]
        self.path = self.home / "items.json"
        row = self.demo.model_dump(mode="json", exclude={"platform", "origin", "sales"})
        row.update(
            brand="Ácme",
            model="Play-X",
            variant="128 GB",
            url="https://es.wallapop.com/item/portatil-123",
        )
        self.path.write_text(json.dumps([row]))
        self.adapter = WallapopExport(self.path)

    async def test_exports_catalog_and_archive(self):
        csv = self.home / "items.csv"
        csv.write_text(
            "external_id,title,description,price,currency,category,state,created,updated,brand,model,variant,price_confirmed,url\n"
            "demo-0,Portátil,,1,EUR,Consolas,disponible,2026-01-01T10:00:00Z,2026-01-04T10:00:00Z,ACME,Play X,128 GB,false,https://www.ebay.es/itm/1234567890\n"
        )
        both = Combined(self.adapter, EbayExport(csv))
        items = await both.fetch()
        self.assertEqual(
            [i.external_id for i in items], ["wallapop_demo-0", "ebay_demo-0"]
        )
        self.assertFalse(self.store.ingest(items))
        path = self.home / "history.json"
        recent = datetime.now(UTC) - timedelta(days=2)
        rows = [
            {
                "platform": "wallapop",
                "origin": "observado",
                "currency": "EUR",
                "brand": "acme",
                "model": "Play X",
                "variant": "128 gb",
                "category": "consolas",
                "sale": {
                    "sale_id": str(i),
                    "amount": 21000,
                    "days": i + 1,
                    "verified": True,
                    "sold_at": (recent - timedelta(days=i)).isoformat(),
                },
            }
            for i in range(3)
        ]
        path.write_text(json.dumps(rows))
        self.assertEqual(import_sales(self.store, path), 3)
        self.assertEqual(import_sales(self.store, path), 0)
        self.assertEqual(len(self.store.ingest(items)), 1)
        data = self.store.dashboard()
        self.assertEqual(data["product_count"], 1)
        self.assertEqual(data["catalog"][0]["median_ask"], 12000)
        self.assertEqual(data["catalog"][0]["supply"], 2)
        self.assertEqual(data["sectors"][0]["sales"], 3)
        self.assertEqual(data["rows"][0]["value"]["confidence"], "alta")
        self.assertEqual(data["alerts"][0]["url"], items[0].url)
        self.assertFalse(data["rows"][1]["value"]["opportunity"])
        self.assertEqual(len(self.store.sales("wallapop_demo-0")), 3)
        items[0].variant = "256 GB"
        self.store.ingest(items)
        self.assertEqual(self.store.dashboard()["product_count"], 2)
        self.assertEqual(self.store.sales("wallapop_demo-0"), [])
        csv.write_text("bad csv")
        with self.assertRaises(ValueError):
            await both.fetch()

    async def test_no_mixing_or_stale_demand(self):
        real = (await self.adapter.fetch())[0]
        self.demo.brand = real.brand
        self.demo.model = real.model
        self.demo.variant = real.variant
        real.sales = [
            s.model_copy(update={"sold_at": datetime.now(UTC) - timedelta(days=95)})
            for s in self.demo.sales
        ]
        self.store.ingest([self.demo, real])
        data = self.store.dashboard()
        self.assertEqual(data["product_count"], 2)
        self.assertEqual(data["rows"][1]["value"]["comparable_count"], 0)
        self.assertEqual(data["rows"][1]["value"]["confidence"], "baja")
        with self.assertRaises(ValueError):
            await WallapopExport(DEMO).fetch()

    async def test_queue_recovery_and_suspension(self):
        fail = AsyncMock()
        fail.send.side_effect = TimeoutError()
        monitor = Monitor(self.store, Fixtures(DEMO), fail)
        with self.assertLogs("empire.monitor"):
            await monitor.scan()
        self.assertEqual(self.store.dashboard()["queue"], {"pending": 1})
        deliver = AsyncMock()
        retry = Monitor(Store(self.store.path), Fixtures(DEMO), deliver)
        await retry.flush()
        deliver.send.assert_not_awaited()
        self.store.movement(op(0, "available", 1))
        with patch("empire.storage.time.time", return_value=9_000_000_000):
            await retry.flush()
        self.assertEqual(self.store.dashboard()["queue"], {"suspended": 1})
        self.store.movement(op(1, "available", 50000))
        await retry.flush()
        await retry.scan()
        deliver.send.assert_awaited_once()
        self.assertEqual(self.store.dashboard()["queue"], {"sent": 1})

    async def test_bounded_retries(self):
        fail = AsyncMock()
        fail.send.side_effect = TimeoutError()
        monitor = Monitor(self.store, Fixtures(DEMO), fail)
        with self.assertLogs("empire.monitor"):
            await monitor.scan()
            for _ in range(7):
                with self.store.connection() as db:
                    db.execute("UPDATE outbox SET due=0")
                await monitor.flush()
        self.assertEqual(fail.send.await_count, 5)
        self.assertEqual(self.store.dashboard()["queue"], {"failed": 1})

    async def test_history_import_and_conflicts(self):
        from empire.maintenance import import_prices

        await Monitor(self.store, self.adapter).scan()
        data = json.loads(self.path.read_text())[0]
        data["price"] = 18000
        archive = self.home / "prices.json"
        previous = {
            "platform": "wallapop",
            "observed": (datetime.now(UTC) - timedelta(days=1)).isoformat(),
            "listing": data,
        }
        archive.write_text(json.dumps([previous]))
        self.assertEqual(import_prices(self.store, archive), 1)
        self.assertEqual(import_prices(self.store, archive), 0)
        self.assertEqual(self.store.dashboard()["rows"][0]["value"]["change"], -6000)
        self.assertEqual(
            [r["price"] for r in self.store.history("wallapop_demo-0")], [12000, 18000]
        )
        data["price"] = 15000
        archive.write_text(json.dumps([previous]))
        with self.assertRaises(ValueError):
            import_prices(self.store, archive)

    async def test_title_match_competition_and_trend(self):
        now = datetime.now(UTC)
        item = (await self.adapter.fetch())[0]
        item.favorites = 2
        item.sales = [
            self.demo.sales[0].model_copy(
                update={
                    "sale_id": str(i),
                    "sold_at": now - timedelta(days=1 + i * 14),
                    "amount": 21000 if i < 3 else 20000,
                }
            )
            for i in range(6)
        ]
        item.sales[3].sold_at = now - timedelta(days=46)
        match = item.model_copy(
            update={
                "external_id": "second",
                "price": 15000,
                "title": "ACME PLAY X 128GB",
                "brand": None,
                "model": None,
                "variant": None,
                "sales": [],
                "favorites": 4,
            }
        )
        third = item.model_copy(
            update={"external_id": "third", "price": 14000, "favorites": 3, "sales": []}
        )
        self.store.ingest([item, match, third])
        data = self.store.dashboard()
        self.assertEqual(data["product_count"], 1)
        matched = next(
            r["value"] for r in data["rows"] if r["item"]["external_id"] == "second"
        )
        self.assertTrue(matched["inferred"])
        self.assertEqual(matched["trend"], 5)
        self.assertEqual(matched["cheaper"], 2)
        self.assertEqual(matched["popularity"], 100)
        self.assertEqual(len(self.store.sales("second")), 6)
        match.title = "ACME PLAY X 128GB PLUS"
        self.store.ingest([item, match, third])
        self.assertEqual(len(self.store.sales("second")), 0)

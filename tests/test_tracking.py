import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from empire.adapters import Fixtures
from empire.domain import Search, Settings
from empire.storage import SCHEMA, V2, Store
from tests.test_engine import DEMO


class Tracking(unittest.TestCase):
    def setUp(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))) / "test.db"
        self.store = Store(path, initial_minimum=1000)
        self.items = Fixtures(DEMO)._read()
        self.offer = self.items[0]

    def test_v2_upgrade_preserves_filters(self):
        self.assertEqual(self.store.current().minimum, 1000)
        legacy = self.store.path.with_name("old.db")
        with closing(sqlite3.connect(legacy)) as db:
            db.executescript(SCHEMA)
            db.execute(
                "INSERT INTO config VALUES(1,?)", ('{"budget":25000,"minimum":200}',)
            )
            db.executescript(V2)
        store = Store(legacy, initial_minimum=1000)
        self.assertEqual(store.current().minimum, 200)
        store.ingest(self.items)
        self.assertEqual(Store(legacy).dashboard()["capital"]["available"], 25000)
        with store.connection() as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 3)

    def test_category_filters_and_matching(self):
        cfg = Settings(
            searches=[Search(category="consolas"), Search(query="Consola portátil")],
            category_limits={"Consolas": {"maximum": 11999}},
            discovery=False,
        )
        self.store.configure(cfg)
        self.assertFalse(self.store.ingest(self.items))
        data = self.store.dashboard()
        self.assertEqual(data["total"], 6)
        self.assertEqual(len(data["watches"]), 2)
        self.assertFalse(data["discovery"])
        cfg.category_limits["Consolas"].maximum = 13000
        self.store.configure(cfg)
        self.store.ingest(self.items)
        for q in data["watches"]:
            self.assertEqual(self.store.dashboard(watch=q["key"])["total"], 1)
        self.assertEqual(len(self.store.dashboard()["alerts"]), 1)

    def test_complete_alert_and_duplicate(self):
        self.offer.shared_ref = "shared-1"
        self.offer.url = "https://es.wallapop.com/item/demo-0"
        self.offer.image_url = "https://i.ebayimg.com/images/p/photo.jpg"
        other = self.offer.model_copy(
            update={
                "external_id": "cross",
                "platform": "ebay",
                "url": None,
                "sales": [],
            }
        )
        self.assertEqual(len(self.store.ingest([self.offer, other])), 1)
        self.store.ingest([self.offer, other])
        report = self.store.dashboard()
        self.assertEqual(sum(bool(r["value"]["duplicate"]) for r in report["rows"]), 1)
        self.assertEqual(report["catalog"][0]["supply"], 1)
        self.assertEqual(len(report["alerts"]), 1)
        alert = report["alerts"][0]
        self.assertEqual(alert["detail"]["photo"], self.offer.image_url)
        self.assertTrue(alert["detail"]["reasons"])
        self.assertEqual(alert["detail"]["days"], 8)
        self.assertEqual(alert["detail"]["roi"], 57.89)
        self.assertIn(alert["detail"]["priority"], ["alta", "media", "normal"])
        self.assertEqual(report["discovery"][0]["sales"], 3)

    def test_velocity_requires_history_and_never_justifies_purchase(self):
        base = datetime.now(UTC) - timedelta(days=1)
        self.offer.sales = []
        for i, count in enumerate([4, 8, 14]):
            self.offer.favorites = count
            with patch("empire.storage.datetime", wraps=datetime) as clock:
                clock.now.return_value = base + timedelta(hours=i)
                self.store.ingest([self.offer])
            row = self.store.dashboard()["rows"][0]["value"]
            self.assertEqual(row["favorites_daily"], 120.0 if i == 2 else None)
            self.assertFalse(row["opportunity"])
        self.assertEqual(
            [x["favorites"] for x in self.store.history("demo-0")], [14, 8, 4]
        )

    def test_quality_separation(self):
        for field, value in [
            ("condition", "usado"),
            ("version", "Pro"),
            ("accessories", ["cargador"]),
            ("defects", ["pantalla"]),
            ("warranty", "6 meses"),
        ]:
            with self.subTest(field=field):
                other = self.offer.model_copy(
                    update={"external_id": "other", "sales": [], field: value}
                )
                self.store.ingest([self.offer, other])
                self.assertEqual(self.store.dashboard()["product_count"], 2)
                self.assertEqual(self.store.sales("other"), [])

    def test_freshness_rank_and_performance(self):
        rows = [
            self.offer.model_copy(
                update={
                    "external_id": f"id{i}",
                    "title": f"Producto {i}",
                    "sales": [],
                    "created": self.offer.created + timedelta(seconds=i),
                }
            )
            for i in range(1000)
        ]
        start = time.perf_counter()
        self.store.ingest(rows)
        ingest = time.perf_counter() - start
        start = time.perf_counter()
        data = self.store.dashboard(order="new", size=24)
        dashboard = time.perf_counter() - start
        self.assertEqual(data["rows"][0]["item"]["external_id"], "id999")
        self.assertEqual(data["total"], 1000)
        self.assertEqual(len(data["rows"]), 24)
        print(f"1000 anuncios: ingest={ingest:.3f}s dashboard={dashboard:.3f}s")
        self.assertLess(ingest + dashboard, 10)

    def test_alert_only_new_low(self):
        for price, expected in [
            (12000, 1),
            (12500, 0),
            (12100, 0),
            (11000, 1),
            (12000, 0),
        ]:
            self.offer.price = price
            self.assertEqual(len(self.store.ingest([self.offer])), expected)

    def test_historical_discovery_without_active_listing(self):
        import json

        from empire.maintenance import import_sales

        archive = self.store.path.with_suffix(".json")
        sales = [
            {
                "platform": "ebay",
                "origin": "observado",
                "currency": "EUR",
                "category": "Consolas",
                "model": "X",
                "sale": {
                    "sale_id": str(i),
                    "amount": 13000,
                    "verified": True,
                    "sold_at": datetime.now(UTC).isoformat(),
                    "days": 5,
                },
            }
            for i in range(3)
        ]
        archive.write_text(json.dumps(sales))
        self.assertEqual(import_sales(self.store, archive), 3)
        data = self.store.dashboard()
        self.assertEqual(data["total"], 0)
        candidate = data["discovery"][0]
        self.assertIsNone(candidate["margin"])
        self.assertTrue(candidate["search"]["experimental"])
        self.assertEqual(candidate["sales"], 3)

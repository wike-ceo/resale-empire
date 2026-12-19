"""Reproducible cohorts. No filesystem/network inputs other than the synthetic fixture."""

import json
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from empire.adapters import Fixtures
from empire.backtest import evaluate, metrics
from empire.cohorts import append, cohorts, import_followup
from empire.demand import describe, strategies
from empire.domain import Evidence, Settings, State
from empire.maintenance import copy_database
from empire.market import product, signals, valuation
from empire.portfolio import allocate
from empire.storage import Store
from empire.survival import Followup, estimate
from tests.prediction_demo import BASE, CUTOFF, END, sample, synthetic
from tests.test_engine import DEMO


class SurvivalTests(unittest.TestCase):
    def test_exact_curve_ties_median_confidence(self):
        fit = estimate(sample())
        self.assertEqual(fit["median"], 25)
        self.assertEqual(fit["censored"], 10)
        self.assertEqual(list(fit["horizons"]), ["1", "3", "7", "14", "30"])
        for point, expected in zip(
            fit["horizons"].values(), [0.1, 0.2, 0.25, 0.35, 0.5], strict=True
        ):
            self.assertEqual(point["probability"], expected)
            self.assertLess(point["low"], expected)
            self.assertGreater(point["high"], expected)
        self.assertEqual(fit["horizons"]["1"]["at_risk"], 20)

    def test_censoring_and_support(self):
        fit = estimate(sample() + [Followup(1, False, 21000)] * 4)
        self.assertEqual(fit["horizons"]["1"]["at_risk"], 24)
        self.assertEqual(fit["horizons"]["3"]["at_risk"], 17)
        self.assertAlmostEqual(
            fit["horizons"]["3"]["probability"], 1 - (22 / 24) * (16 / 18), places=6
        )
        for group in ([], sample()[:11], sample()[:10] * 2, sample()[10:] * 2):
            self.assertTrue(estimate(group)["reason"])
        short = estimate(sample()[:6] + [Followup(12, False, 10000)] * 7)
        self.assertIsNotNone(short["horizons"]["7"])
        self.assertIsNone(short["horizons"]["14"])
        self.assertIsNone(short["median"])

    def test_calibration(self):
        m = metrics([(0.2, 0, 0.5), (0.2, 1, 0.5), (0.6, 1, 0.5)])
        self.assertAlmostEqual(m["brier"], (0.04 + 0.64 + 0.16) / 3)
        self.assertEqual(m["baseline_brier"], 0.25)
        self.assertAlmostEqual(m["ece"], 1 / 3)
        self.assertIsNone(metrics([]))

    def test_no_probability_before_first_event(self):
        fit = estimate(
            [Followup(5, True, 21000)] * 6 + [Followup(20, False, 21000)] * 6
        )
        self.assertIsNone(fit["horizons"]["1"])
        self.assertIsNone(fit["horizons"]["3"])
        self.assertIsNone(fit["horizons"]["30"])


class PredictionTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        self.store = Store(self.home / "book.sqlite3")
        self.item = Fixtures(DEMO)._read()[0]

    def test_asof_backtest_no_future_leak(self):
        with self.store.connection() as db:
            synthetic(db)
            cutoff = CUTOFF.timestamp()
            before = cohorts(db, cutoff)
            report = evaluate(db, cutoff, END.timestamp(), "sintético")
            self.assertEqual(report["train"], 24)
            self.assertEqual(report["test"], 24)
            self.assertAlmostEqual(
                report["horizons"]["30"]["ipcw_brier"], 0.24994, places=5
            )
            self.assertEqual(report["horizons"]["30"]["metrics"]["no_sale_brier"], 0.5)
            self.assertIsNone(report["median_time_sold_only"]["mae_days"])
            self.assertEqual(report["horizons"]["7"]["early_censors"], 4)
            self.assertEqual(report["horizons"]["7"]["metrics"]["evaluated"], 20)
            self.assertEqual(evaluate(db, cutoff, END.timestamp())["test"], 0)
            # Event happened before the cut, but was only disclosed afterwards.
            copy = self.item.model_copy(
                update={"external_id": "late", "created": BASE, "updated": BASE}
            )
            append(db, copy, product(copy), BASE.timestamp(), "a", strict=True)
            copy.sold_at = copy.updated = BASE + timedelta(days=3)
            copy.state = State.SOLD
            copy.sale_price = 20000
            append(db, copy, product(copy), cutoff + 500, "b", strict=True)
            self.assertEqual(cohorts(db, cutoff), before)
            self.assertEqual(evaluate(db, cutoff, END.timestamp(), "sintético"), report)
            self.assertNotEqual(cohorts(db, cutoff + 600), before)
            with self.assertRaises(ValueError):
                evaluate(db, END.timestamp(), cutoff)

    def test_reopen_and_backup(self):
        with self.store.connection() as db:
            synthetic(db)
        self.store.ingest([self.item])
        reopened = Store(self.store.path)
        report = reopened.dashboard()
        self.assertEqual(report["analytics"]["rank"][0]["origin"], "sintético")
        self.assertEqual(
            report["analytics"]["portfolios"]["sintético"]["picks"][0]["id"], "demo-0"
        )
        self.assertEqual(report["capital"]["invested"], 0)
        restored = self.home / "restored.db"
        copy_database(self.store.path, restored, restore=True)
        other = Store(restored).dashboard()
        self.assertEqual(report["analytics"]["rank"], other["analytics"]["rank"])
        self.assertEqual(report["rows"][0]["value"]["forecast"]["units"], 48)

    def test_migration_from_v3_and_repeat(self):
        import sqlite3
        from contextlib import closing

        from empire.storage import SCHEMA, V2, V3

        legacy = self.home / "legacy.sqlite3"
        with closing(sqlite3.connect(legacy)) as db:
            db.executescript(SCHEMA)
            db.execute(
                "INSERT INTO config VALUES(1,?)", ('{"budget":45000,"minimum":770}',)
            )
            db.executescript(V2)
            db.executescript(V3)
        for _ in range(2):
            upgraded = Store(legacy)
            self.assertEqual(upgraded.current().minimum, 770)
            self.assertEqual(upgraded.dashboard()["capital"]["available"], 45000)
            with upgraded.connection() as db:
                self.assertEqual(
                    db.execute("SELECT version FROM analytics_schema").fetchone()[0], 1
                )
                self.assertEqual(
                    db.execute("PRAGMA integrity_check").fetchone()[0], "ok"
                )

    def test_daily_counts_price_quality_and_seller_privacy(self):
        self.item.seller_ref = "hidden_identifier"
        self.item.favorites = 9
        self.store.ingest([self.item])
        self.store.ingest([self.item])
        report = self.store.dashboard()
        self.assertNotIn("hidden_identifier", str(report))
        data = report["rows"][0]["value"]["demand"]
        self.assertEqual(len(data["supply_history"]), 1)
        self.assertEqual(data["supply_history"][0]["active"], 1)
        self.assertEqual(data["price_quality"], 1)
        self.assertEqual(data["favorites_per_day"], 3)
        self.store.ingest([])
        self.assertEqual(
            self.store.dashboard()["rows"][0]["value"]["demand"]["supply_history"][0][
                "active"
            ],
            0,
        )

    def test_shared_refs_and_multiple_platforms_one_followup(self):
        self.item.shared_ref = "id"
        self.store.ingest([self.item])
        other = self.item.model_copy(
            update={
                "platform": "ebay",
                "external_id": "other",
                "sales": [],
                "updated": self.item.updated + timedelta(days=2),
            }
        )
        self.store.ingest([other])
        with self.store.connection() as db:
            self.assertEqual(
                cohorts(db, datetime.now(UTC).timestamp())[product(self.item)],
                [Followup(2, False, self.item.price)],
            )

    def test_followup_rejects_bad_clock_and_provenance(self):
        path = self.home / "input.json"
        offer = self.item.model_copy(update={"model": "Demo", "sales": []})
        record = {
            "platform": "wallapop",
            "trace": "source",
            "known_at": BASE.isoformat(),
            "listing": offer.model_dump(mode="json", exclude={"platform", "origin"}),
        }
        for row in [
            record,
            record | {"known_at": (datetime.now(UTC) + timedelta(days=5)).isoformat()},
            record | {"trace": ""},
            record | {"listing": record["listing"] | {"origin": "sintético"}},
        ]:
            path.write_text(json.dumps([row]))
            with self.assertRaises(ValueError):
                import_followup(self.store, path)

    def test_followup_import_and_rollback(self):
        path = self.home / "events.json"
        start = datetime.now(UTC) - timedelta(days=50)
        rows = []
        for i in range(20):
            item = self.item.model_copy(
                update={
                    "model": "Demo",
                    "external_id": f"ref_{i}",
                    "created": start,
                    "updated": start,
                    "sales": [],
                    "price": 21000,
                }
            )

            def record(item):
                return {
                    "trace": "batch_A",
                    "platform": "ebay",
                    "known_at": item.updated.isoformat(),
                    "listing": item.model_dump(
                        mode="json", exclude={"platform", "origin"}
                    ),
                }

            rows.append(record(item))
            item.updated = start + timedelta(days=40 if i >= 10 else i + 1)
            if i < 10:
                item.state = State.SOLD
                item.sale_price = 21000
                item.sold_at = item.updated
            rows.append(record(item))
        path.write_text(json.dumps(rows))
        self.assertEqual(import_followup(self.store, path), 40)
        self.assertEqual(import_followup(self.store, path), 0)
        offer = self.item.model_copy(
            update={
                "external_id": "ebay_current",
                "platform": "ebay",
                "origin": "observado",
                "model": "Demo",
                "sales": [],
                "created": start,
                "updated": datetime.now(UTC),
            }
        )
        self.store.ingest([offer])
        data = self.store.dashboard()
        v = data["rows"][0]["value"]
        self.assertEqual(v["demand"]["sales"]["60"], 10)
        self.assertEqual(v["forecast"]["horizons"]["30"]["probability"], 0.5)
        self.assertEqual(v["strategies"][0]["days"], 10)
        self.assertTrue(v["opportunity"])
        self.assertEqual(data["analytics"]["portfolios"]["observado"]["cost"], 13300)
        self.assertEqual(data["capital"]["available"], 50000)
        rows[0]["listing"]["external_id"] = "new"
        rows[1]["listing"]["sale_price"] = 99
        path.write_text(json.dumps(rows))
        with self.assertRaises(ValueError):
            import_followup(self.store, path)
        with self.store.connection() as db:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM followup").fetchone()[0], 41
            )

    def test_no_sale_from_absence(self):
        self.store.ingest([self.item])
        self.item.updated += timedelta(hours=3)
        self.store.ingest([self.item])
        self.store.ingest([])
        with self.store.connection() as db:
            group = cohorts(db, datetime.now(UTC).timestamp())[product(self.item)]
        self.assertEqual(group, [Followup(0.125, False, self.item.price)])

    def test_windows_hhi_and_seasonality(self):
        sales = [
            Evidence(
                sale_id=str(i),
                verified=True,
                sold_at=END - timedelta(days=days),
                amount=15000 + i,
            )
            for i, days in enumerate([1, 1, 2, 3, 7, 8, 9, 14, 30, 60, 90, 91, -1])
        ]
        offers = [
            self.item.model_copy(update={"seller_ref": k}) for k in ["a", "b", "a"]
        ]
        data = describe(sales, offers, END)
        self.assertEqual(data["sales"], {"7": 5, "14": 8, "30": 9, "60": 10, "90": 11})
        self.assertEqual(data["seller_hhi"], 0.556)
        self.assertEqual(data["demand_supply"], 3)
        self.assertEqual(data["turnover"], 0.75)
        self.assertEqual(data["saturation"], 0.33)
        self.assertTrue(data["emerging"])
        self.assertIsNone(data["seasonality"])
        self.assertIsNone(describe([], offers + [self.item], END)["seller_hhi"])
        seasonal = [
            sales[0].model_copy(update={"sold_at": datetime(y, m, 1, tzinfo=UTC)})
            for y in [2021, 2022]
            for m in range(1, 13)
        ]
        self.assertEqual(describe(seasonal, offers, END)["seasonality"], [1] * 12)

    def test_pricing_and_net_costs(self):
        self.store.configure(Settings(commission_bps=1000, depreciation_bps=500))
        self.store.ingest([self.item])
        row = self.store.dashboard()["rows"][0]["value"]
        self.assertEqual(row["margin"], 4550)
        self.assertEqual(row["strategies"][0]["profit"], 4550)
        self.assertEqual(len({s["price"] for s in row["strategies"]}), 3)
        self.assertEqual(row["strategies"][0]["below"], 0)
        self.assertTrue(all(s["days"] is None for s in row["strategies"]))
        self.assertIsNone(row["demand"]["sales"]["90"])
        self.assertEqual(strategies([], [1, 2, 3], sample()), [])
        with self.assertRaises(ValueError):
            Settings(commission_bps=9500, depreciation_bps=501)

    def test_anomalies_explained(self):
        for text in [
            "lote precio por unidad",
            "sin probar",
            "batería hinchada",
            "autenticidad desconocida",
        ]:
            v = valuation(
                self.item.model_copy(update={"description": text}), Settings(), 50000, 1
            )
            self.assertTrue(v["risk"])
            self.assertFalse(v["opportunity"])
        self.assertTrue(
            signals(self.item.model_copy(update={"variant": "256 GB"}), 21000)[2]
        )
        self.assertTrue(signals(self.item, 2000)[1])
        self.assertTrue(signals(self.item, 90000)[1])
        self.item.description = "Se entrega con funda roja y dos mandos"
        self.item.seller_ref = "vendor"
        other = self.item.model_copy(update={"external_id": "other", "sales": []})
        self.store.ingest([self.item, other])
        self.assertTrue(all(r["value"]["risk"] for r in self.store.dashboard()["rows"]))

    def test_sudden_shift(self):
        self.item.sales = [
            Evidence(
                sale_id=str(i),
                verified=True,
                days=2,
                amount=20000 if i < 3 else 30000,
                sold_at=self.item.updated - timedelta(days=60 if i < 3 else 2),
            )
            for i in range(6)
        ]
        self.assertIn(
            "cambio brusco", valuation(self.item, Settings(), 50000, 1)["risk"][0]
        )


class PortfolioTests(unittest.TestCase):
    @staticmethod
    def offer(key, cost, profit, category="Audio"):
        return {
            "id": key,
            "title": key,
            "cost": cost,
            "margin": profit,
            "category": category,
            "risk_penalty": 0,
            "forecast": estimate(sample()),
        }

    def test_basket_vs_single_and_caps(self):
        options = [
            self.offer("A", 10000, 3000),
            self.offer("B", 5000, 2000),
            self.offer("C", 5000, 2000),
        ]
        p = allocate(options, 11000, Settings(reserve=1000))
        self.assertEqual(p["cost"], 10000)
        self.assertEqual(p["expected"], 2000)
        self.assertEqual(p["recovery"], 5000)
        self.assertEqual(p["recovery_curve"]["30"]["probability"], p["recovery"])
        self.assertLess(p["recovery_curve"]["1"]["high"], p["recovery"])
        self.assertLess(p["recovery_curve"]["30"]["low"], p["recovery"])
        self.assertEqual(p["best_single"]["id"], "A")
        self.assertEqual(len(p["picks"]), 2)
        p = allocate(
            options,
            11000,
            Settings(reserve=1000, category_limits={"audio": {"allocation": 6000}}),
        )
        self.assertEqual(p["cost"], 5000)
        self.assertEqual(p["remaining"], 5000)
        self.assertFalse(allocate(options, 11000, Settings(reserve=6100))["picks"])

    def test_diversification_risk_and_hurdle(self):
        opts = [
            self.offer("a", 5000, 2000),
            self.offer("b", 5000, 2000),
            self.offer("c", 5000, 1950, "Juegos"),
        ]
        p = allocate(opts, 10000, Settings())
        self.assertEqual(len({i["category"] for i in p["picks"]}), 2)
        opts[2]["risk_penalty"] = 0.5
        self.assertNotIn(
            "c", [i["id"] for i in allocate(opts, 10000, Settings())["picks"]]
        )
        self.assertFalse(allocate(opts, 10000, Settings(hurdle_bps=9000))["picks"])

    def test_same_day_is_distinct_from_unknown_duration(self):
        option = self.offer("A", 3000, 1200)
        cfg = Settings(hurdle_bps=1000)
        option["forecast"]["median"] = 0
        same_day = allocate([option], 5000, cfg)["picks"][0]
        self.assertEqual(same_day["hurdle"], 10)
        option["forecast"]["median"] = None
        missing = allocate([option], 5000, cfg)["picks"][0]
        self.assertEqual(missing["hurdle"], 300)
        self.assertIsNone(missing["days"])

    def test_unknown_unsupported(self):
        opt = self.offer("A", 10000, 1000)
        opt["forecast"] = estimate([])
        self.assertEqual(allocate([opt], 50000, Settings())["unsupported"], 1)

    def test_approximation_preserves_cash(self):
        opt = [self.offer(str(i), 500, 300) for i in range(40)]
        p = allocate(opt, 5100, Settings())
        self.assertTrue(p["approximate"])
        self.assertEqual(p["cost"], 5000)
        self.assertEqual(len(p["picks"]), 10)

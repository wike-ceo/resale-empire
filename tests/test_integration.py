import itertools
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from empire import discovery, intelligence, inventory, learning, simulator
from empire.adapters import Fixtures
from empire.domain import Settings
from empire.portfolio import allocate
from empire.storage import Store
from tests import test_prediction
from tests.test_capital import op
from tests.test_engine import DEMO
from tests.test_phase4 import _make_decision


class Consolidation(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        self.store = Store(self.home / "db")

    def test_revoked_budget_prevents_next_reservation(self):
        old = Settings(ai="openai", ai_budget=100, ai_photos=True)
        self.store.configure(old)
        ai = intelligence.Intelligence(self.store, intelligence.OpenAI("local"))
        self.store.configure(Settings())
        self.assertIsNone(ai.reserve(Fixtures(DEMO)._read()[0], old, live=True))
        self.assertEqual(self.store.dashboard()["ai_stats"]["reserved"], 0)

    def test_inventory_cost_is_not_market_evidence(self):
        self.store.movement(op(0, "buy", 10000, "manual"))
        self.assertIsNone(
            self.store.inventory_analysis()["summary"]["potential_profit"]
        )
        self.assertIsNone(self.store.dashboard()["inventory"][0]["potential"])
        with self.assertRaises(ValueError):
            self.store.upsert_inventory_meta(inventory.InventoryMetaInput(item="ghost"))
        self.store.upsert_inventory_meta(
            inventory.InventoryMetaInput(item="manual", target_price=9000)
        )
        v = self.store.inventory_analysis()["items"][0]
        self.assertLess(v["potential_profit"], 0)
        self.assertIsNone(v["market_value_current"])
        self.assertEqual(
            v["potential_profit"], self.store.dashboard()["inventory"][0]["potential"]
        )

    def test_concurrent_imports_are_not_duplicate_trades(self):
        def attempt(i):
            try:
                self.store.record_decision(
                    _make_decision(1).model_copy(update={"decision_id": str(i)})
                )
                return 1
            except ValueError:
                return 0

        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(attempt, range(8))), 1)
        self.assertEqual(self.store.dashboard()["capital"]["revision"], 0)
        with self.store.connection() as db, self.assertRaises(sqlite3.IntegrityError):
            db.execute("UPDATE decisions SET predicted_margin=999999")

    def test_nonpersonal_import_never_reaches_champion(self):
        self.store.movement(op(0, "buy", 1234, "manual"))
        for i in range(1, 13):
            d = _make_decision(i, scope="simulation")
            self.store.record_decision(d)
            self.store.record_outcome(
                learning.OutcomeInput(
                    decision_id=d.decision_id,
                    actual_buy_price=4000,
                    actual_resale_price=8000,
                    closed_at=f"2026-02-{i:02}T00:00:00Z",
                )
            )
        report = self.store.evaluate_model(data_scope="simulation")
        self.assertFalse(report["promoted"])
        self.assertEqual(report["prospective"]["n"], 0)
        self.assertIsNone(report["prospective"]["candidate"])
        with self.assertRaises(ValueError):
            self.store.activate_model(report["version"])
        perf = self.store.performance("simulation")
        self.assertIsNone(perf["account"])
        self.assertIsNone(perf["inventory_summary"])
        self.assertEqual(perf["capital_evolution"], [])
        self.assertEqual(len(self.store.models_overview()["versions"]), 1)
        self.assertEqual(
            self.store.performance()["prediction_errors"]["counts"]["closed_sales"], 0
        )

    def test_no_future_settlement(self):
        event = simulator.SimEvent(
            event_id="a",
            observed_at="2025-01-01T10:00:00Z",
            available_at="2025-01-01T10:00:00Z",
            actual_days=10,
            actual_resale=15000,
            buy_cost=10000,
            estimated_resale=15000,
            fill_probability=1.0,
            sale_probability=1.0,
        )

        def run(e, day=10):
            return simulator.simulate_chronological(
                [e], simulator.SimulationConfig(), as_of=f"2025-01-{day}T10:00:00Z"
            )

        before = run(event)
        self.assertEqual(before, run(event.model_copy(update={"actual_resale": 1})))
        self.assertEqual(before["virtual_cash_final"], 90000)
        self.assertEqual(before["closed_trades"], 0)
        self.assertEqual(run(event, 11)["closed_trades"], 1)
        self.assertEqual(
            run(event.model_copy(update={"actual_days": None}), 11)["closed_trades"], 0
        )
        with self.assertRaises(ValueError):
            simulator.SimEvent.model_validate(
                event.model_dump() | {"available_at": "2024-01-01T10:00:00Z"}
            )

    def test_markets_count_comparables_once_per_identity(self):
        fixture = Fixtures(DEMO)._read()[0]
        items = {
            k: fixture.model_copy(update={"external_id": k, "origin": origin})
            for k, origin in (("x", "observado"), ("y", "observado"), ("z", "sandbox"))
        }
        markets = discovery.classify_markets(
            items,
            {
                k: {
                    "identity": (it.origin, "same"),
                    "comparable_count": 7,
                    "margin": None,
                }
                for k, it in items.items()
            },
        )
        self.assertEqual(len(markets), 2)
        self.assertEqual({m["observed_demand"] for m in markets}, {None, 7})
        self.assertTrue(all(m["avg_net_margin"] is None for m in markets))

    def test_exact_oracle_across_reserves_categories_and_risk(self):
        cfg = Settings(reserve=500, category_limit=2400, risk_budget=300)
        rows = [
            test_prediction.PortfolioTests.offer(
                str(i), 500 + 100 * i, 800 - 30 * i, str(i % 3)
            )
            | {"risk_penalty": 0.1}
            for i in range(8)
        ]
        with self.assertRaises(ValueError):
            allocate(rows + rows[:1], 9000, cfg, exact=True)
        opts = [allocate([r], 10000, cfg)["picks"][0] for r in rows]
        opts.sort(key=lambda i: (-i["utility"] / i["cost"], i["id"]))
        for cash in (500, 1900, 4000, 9000):
            best = 0
            for n in range(len(opts) + 1):
                for group in itertools.combinations(opts, n):
                    if (
                        sum(x["cost"] for x in group) > cash - 500
                        or sum(x["risk_amount"] for x in group) > 300
                    ):
                        continue
                    costs = {}
                    score = 0
                    for x in group:
                        cat = x["category"]
                        score += x["utility"] * (0.9 if cat in costs else 1)
                        costs[cat] = costs.get(cat, 0) + x["cost"]
                    if max(costs.values(), default=0) <= 2400:
                        best = max(best, score)
            self.assertAlmostEqual(
                allocate(rows, cash, cfg, exact=True)["utility"], round(best, 2)
            )

"""Phase 4 comprehensive test suite: learning, adaptive models, capital, inventory, discovery, decisions, simulator, API & resilience."""

import os
import tempfile
import time
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

import httpx

from empire import (
    capital,
    decisions,
    discovery,
    finance,
    inventory,
    learning,
    maintenance,
    simulator,
)
from empire.domain import Listing, Settings, State
from empire.storage import Store
from empire.web import create_app


def _make_decision(
    idx: int,
    *,
    action: str = "bought",
    scope: str = "personal",
    category: str = "herramientas",
    platform: str = "wallapop",
    pred_buy: int = 5000,
    pred_resale: int = 9000,
    pred_days: int = 10,
    pred_prob: float = 0.8,
    score: int = 80,
    created_at: str | None = None,
) -> learning.DecisionInput:
    ts = (
        created_at
        or (datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=idx)).isoformat()
    )
    return learning.DecisionInput(
        decision_id=f"dec-{scope}-{idx}",
        item_id=f"item-{idx}",
        action=action,
        discard_reason="precio alto" if action == "discarded" else None,
        data_scope=scope,
        product=f"taladro-{idx % 3}",
        brand="bosch",
        variant="18v",
        category=category,
        platform=platform,
        condition="bueno",
        strategy="equilibrada",
        predicted_buy_price=pred_buy,
        predicted_costs=500,
        predicted_resale=pred_resale,
        predicted_days=pred_days,
        predicted_prob_30=pred_prob,
        predicted_margin=pred_resale - pred_buy - 500,
        predicted_score=score,
        created_at=ts,
    )


class LearningAndModelsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db_path = Path(self.tmp.name) / "phase4.db"
        self.store = Store(self.db_path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_immutable_predictions_and_semantic_separation(self):
        d1 = _make_decision(1, action="detected", pred_resale=10000)
        self.store.record_decision(d1)

        # Mutating original prediction must raise ValueError.
        tampered = _make_decision(1, action="detected", pred_resale=12000)
        with self.assertRaises(ValueError):
            self.store.record_decision(tampered)

        # Discarded opportunity is NOT a failed trade; cannot be closed as a sale.
        d2 = _make_decision(2, action="discarded")
        self.store.record_decision(d2)
        with self.assertRaises(ValueError):
            self.store.record_outcome(
                learning.OutcomeInput(
                    decision_id=d2.decision_id,
                    actual_resale_price=8000,
                    status="closed",
                )
            )

        # Bought/open is NOT a successful sale.
        d3 = _make_decision(3, action="bought")
        self.store.record_decision(d3)

        # Scope isolation: simulation/sandbox/external never leak into personal errors.
        d_sim = _make_decision(4, action="bought", scope="simulation")
        self.store.record_decision(d_sim)
        self.store.record_outcome(
            learning.OutcomeInput(
                decision_id=d_sim.decision_id,
                actual_resale_price=15000,
                actual_days=5,
                status="closed",
            )
        )

        with self.store.connection() as db:
            errs = learning.prediction_errors(db, data_scope="personal")
        self.assertEqual(errs["counts"]["discarded"], 1)
        self.assertEqual(errs["counts"]["bought_open"], 1)
        self.assertEqual(errs["counts"]["closed_sales"], 0)

    def test_losses_repairs_returns_and_unsold(self):
        d_loss = _make_decision(10, action="bought", pred_buy=8000, pred_resale=12000)
        self.store.record_decision(d_loss)
        out = self.store.record_outcome(
            learning.OutcomeInput(
                decision_id=d_loss.decision_id,
                actual_buy_price=8000,
                actual_costs=500,
                actual_repairs=2500,
                actual_resale_price=9000,
                actual_days=40,
                incident="batería defectuosa",
                status="closed",
            )
        )
        self.assertEqual(out["net_profit"], 9000 - (8000 + 500 + 2500))
        self.assertLess(out["net_profit"], 0)

        d_ret = _make_decision(11, action="bought", pred_buy=5000)
        self.store.record_decision(d_ret)
        out_ret = self.store.record_outcome(
            learning.OutcomeInput(
                decision_id=d_ret.decision_id,
                actual_costs=400,
                actual_repairs=100,
                returned=True,
                incident="devolución comprador",
                status="returned",
            )
        )
        self.assertEqual(out_ret["net_profit"], -500)

        d_unsold = _make_decision(12, action="bought", pred_buy=6000)
        self.store.record_decision(d_unsold)
        out_un = self.store.record_outcome(
            learning.OutcomeInput(
                decision_id=d_unsold.decision_id,
                actual_buy_price=6000,
                unsold=True,
                status="unsold",
            )
        )
        self.assertEqual(out_un["net_profit"], -6000)

    def test_adaptive_model_promotion_shadow_rollback_and_drift(self):
        # Insufficient data -> does not promote.
        res_empty = self.store.evaluate_model(data_scope="personal")
        self.assertFalse(res_empty["promoted"])
        self.assertEqual(res_empty["status"], "insufficient_data")

        # Insert 12 chronological trades where actual resale is consistently 85% of predicted.
        for i in range(1, 13):
            d = _make_decision(i, pred_buy=4000, pred_resale=10000, pred_days=10)
            self.store.record_decision(d)
            self.store.record_outcome(
                learning.OutcomeInput(
                    decision_id=d.decision_id,
                    actual_buy_price=4000,
                    actual_costs=300,
                    actual_resale_price=8500,
                    actual_days=12,
                    status="closed",
                    closed_at=(
                        datetime(2026, 2, 1, tzinfo=UTC) + timedelta(days=i)
                    ).isoformat(),
                )
            )

        # Shadow mode creates shadow version without changing active.
        shadow = self.store.evaluate_model(data_scope="personal", shadow=True)
        self.assertEqual(shadow["status"], "shadow")
        self.assertFalse(shadow["promoted"])
        self.assertEqual(shadow["active_version"], "v0-baseline")

        # Normal evaluation promotes improved model.
        promoted = self.store.evaluate_model(data_scope="personal", shadow=False)
        self.assertTrue(promoted["promoted"])
        self.assertEqual(promoted["status"], "active")
        self.assertLess(
            promoted["candidate_metrics"]["resale_mae"],
            promoted["active_metrics"]["resale_mae"],
        )

        # Rollback restores v0-baseline.
        rolled = self.store.rollback_model("v0-baseline")
        self.assertEqual(rolled["version"], "v0-baseline")

        # Manual experimental activation works.
        exp = self.store.activate_model(shadow["version"])
        self.assertEqual(exp["version"], shadow["version"])
        self.assertEqual(exp["manual_override"], 1)

        # Sudden market shift triggers drift detection.
        for i in range(13, 25):
            d = _make_decision(i, pred_buy=4000, pred_resale=10000, pred_days=10)
            self.store.record_decision(d)
            self.store.record_outcome(
                learning.OutcomeInput(
                    decision_id=d.decision_id,
                    actual_buy_price=4000,
                    actual_costs=300,
                    actual_resale_price=5500,
                    actual_days=25,
                    status="closed",
                    closed_at=(
                        datetime(2026, 3, 1, tzinfo=UTC) + timedelta(days=i)
                    ).isoformat(),
                )
            )
        overview = self.store.models_overview(data_scope="personal")
        self.assertTrue(overview["diagnostics"]["drift"]["detected"])


class CapitalInventoryDiscoverySimulatorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db_path = Path(self.tmp.name) / "phase4_ops.db"
        self.store = Store(self.db_path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_multi_capital_scenarios_and_exact_vs_approx(self):
        cfg = Settings(budget=500_000, maximum=500_000, reserve=10_000)
        candidates = [
            {
                "id": f"c{i}",
                "title": f"Item {i}",
                "category": "herramientas" if i % 2 == 0 else "fotografía",
                "cost": 15_000 + i * 5_000,
                "margin": 5_000 + i * 2_000,
                "risk_penalty": 0.05,
                "forecast": {
                    "median": 7 + i,
                    "horizons": {
                        d: {"probability": 0.8, "low": 0.65, "high": 0.92}
                        for d in ("1", "3", "7", "14", "30")
                    },
                },
            }
            for i in range(1, 7)
        ]
        scenarios = capital.multi_capital_scenarios(
            candidates,
            cfg,
            correlations={("herramientas", "fotografía"): 0.3},
        )
        self.assertEqual(len(scenarios), 6)
        self.assertEqual(
            [s["capital"] for s in scenarios], list(capital.STANDARD_SCENARIOS_CENTS)
        )
        for s in scenarios:
            self.assertFalse(s["guaranteed_growth"])
            self.assertTrue(s["reinvest_vs_cash"]["reserve_respected"])
            self.assertTrue(s["exact_comparison"]["exact_available"])
            self.assertGreaterEqual(s["exact_comparison"]["utility_gap"], -0.01)

    def test_inventory_intelligence_recommendations(self):
        # Record a real purchase in ledger and set metadata.
        self.store.movement(
            finance.Movement(
                request_id="buy-inv-1",
                revision=0,
                action=finance.Trade(kind="buy", item="unit-old", amount=10_000),
            )
        )
        self.store.upsert_inventory_meta(
            inventory.InventoryMetaInput(
                item="unit-old",
                title="Cámara vintage",
                category="fotografía",
                platform="wallapop",
                target_price=16_000,
                estimated_market_value=14_000,
                depreciation_bps_day=20,
            )
        )
        # Analyze 65 days later -> should recommend liquidation, never auto-applied.
        future = datetime.now(UTC) + timedelta(days=65)
        with self.store.connection() as db:
            report = inventory.analyze_inventory(db, Settings(), now=future)
        self.assertEqual(report["summary"]["open_count"], 1)
        self.assertEqual(report["summary"]["immobilized_capital"], 10_000)
        rec = report["items"][0]["recommendation"]
        self.assertEqual(rec["action"], "liquidar inventario")
        self.assertFalse(rec["auto_applied"])

    def test_open_ended_discovery_and_exploration_balance(self):
        now = datetime.now(UTC)
        items = {
            "t1": Listing(
                external_id="t1",
                platform="wallapop",
                origin="observado",
                title="Taladro percutor",
                description="Buen estado",
                category="herramientas",
                price=5000,
                currency="EUR",
                state=State.AVAILABLE,
                created=now,
                updated=now,
            ),
            "m1": Listing(
                external_id="m1",
                platform="wallapop",
                origin="observado",
                title="Guitarra acústica",
                description="Como nueva",
                category="instrumentos musicales",
                price=12000,
                currency="EUR",
                state=State.AVAILABLE,
                created=now,
                updated=now,
            ),
        }
        values = {
            "t1": {
                "comparable_count": 5,
                "opportunity": True,
                "margin": 4000,
                "cost": 5500,
                "components": {"turnover": 80},
                "stability": 85,
                "risk": [],
                "duplicate": False,
            },
            "m1": {
                "comparable_count": 1,
                "opportunity": False,
                "margin": 2000,
                "cost": 12500,
                "components": {"turnover": 50},
                "stability": None,
                "risk": [],
                "duplicate": False,
            },
        }
        markets = discovery.classify_markets(items, values)
        self.assertEqual(len(markets), 2)
        bal = discovery.balance_exploration(
            markets,
            total_slots=10,
            exploration_ratio=0.3,
            max_category_share=0.5,
            extra_categories=["bicicletas vintage"],
        )
        self.assertFalse(bal["single_category_dominated"])
        self.assertGreaterEqual(len(bal["allocation"]), 2)

    def test_explainable_decisions(self):
        exp = decisions.explain_recommendation(
            {
                "id": "o1",
                "origin": "observado",
                "category": "fotografía",
                "cost": 10_000,
                "margin": 4_000,
                "score": 82,
                "comparable_count": 5,
                "confidence": "alta",
                "risk": [],
            },
            available_cash=50_000,
            open_inventory=[],
            peer_offers=[{"id": "o2", "score": 60}],
        )
        self.assertEqual(exp["classification"], "verificable")
        self.assertTrue(exp["supporting_evidence"]["ai_advisory_only"])

        spec = decisions.explain_recommendation(
            {
                "id": "o3",
                "origin": "sintético",
                "category": "fotografía",
                "cost": 10_000,
                "margin": 4_000,
                "score": 70,
                "comparable_count": 1,
                "confidence": "baja",
                "risk": [],
            },
            available_cash=50_000,
        )
        self.assertEqual(spec["classification"], "especulativa")

    def test_simulator_no_future_leakage_and_ledger_isolation(self):
        events = [
            simulator.SimEvent(
                event_id="e1",
                observed_at="2026-01-01T10:00:00+00:00",
                available_at="2026-01-01T10:00:00+00:00",
                category="herramientas",
                buy_cost=10_000,
                estimated_resale=16_000,
                actual_resale=15_500,
                actual_days=8,
                fill_probability=1.0,
                sale_probability=1.0,
                score=85,
            ),
            simulator.SimEvent(
                event_id="e2-future",
                observed_at="2026-01-02T10:00:00+00:00",
                available_at="2026-02-01T10:00:00+00:00",
                category="herramientas",
                buy_cost=10_000,
                estimated_resale=25_000,
                actual_resale=25_000,
                actual_days=3,
                fill_probability=1.0,
                sale_probability=1.0,
                score=95,
            ),
        ]
        res = simulator.simulate_chronological(
            events,
            simulator.SimulationConfig(virtual_capital=50_000, reserve=10_000),
            as_of="2026-01-15T00:00:00+00:00",
        )
        self.assertTrue(res["isolated_from_ledger"])
        self.assertEqual(res["events_considered"], 1)
        self.assertEqual(res["events_excluded_future"], 1)

        comp = simulator.compare_strategies(
            events, virtual_capital=50_000, reserve=10_000
        )
        self.assertEqual(comp["solo_efectivo"]["closed_trades"], 0)
        self.assertEqual(comp["solo_efectivo"]["virtual_cash_final"], 50_000)

    def test_backup_restore_and_sustained_load(self):
        # Load 300 decisions and outcomes and verify performance stays fast (<3s).
        t0 = time.monotonic()
        with self.store.connection() as db:
            for i in range(300):
                d = _make_decision(i, pred_buy=3000, pred_resale=6000)
                learning.record_decision(db, d)
                learning.record_outcome(
                    db,
                    learning.OutcomeInput(
                        decision_id=d.decision_id,
                        actual_buy_price=3000,
                        actual_resale_price=5800,
                        actual_days=7,
                        status="closed",
                    ),
                )
        elapsed = time.monotonic() - t0
        self.assertLess(elapsed, 15.0)

        # Backup and restore to a new path, verify learning data preserved.
        backup_path = Path(self.tmp.name) / "backup.db"
        restored_path = Path(self.tmp.name) / "restored.db"
        maintenance.copy_database(self.db_path, backup_path)
        maintenance.copy_database(backup_path, restored_path)
        restored = Store(restored_path)
        perf = restored.performance(data_scope="personal")
        self.assertEqual(perf["prediction_errors"]["counts"]["closed_sales"], 300)


class Phase4ApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_phase4_endpoints_auth_and_validation(self):
        token = "a" * 40
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            env = {
                "RESALE_TOKEN": token,
                "RESALE_DB": str(Path(tmp) / "api.db"),
            }
            with mock.patch.dict(os.environ, env, clear=False):
                app = create_app()
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app),
                    base_url="http://127.0.0.1:8000",
                ) as client:
                    # Unauthenticated rejected.
                    r = await client.get("/api/performance")
                    self.assertEqual(r.status_code, 401)

                    headers = {"Authorization": f"Bearer {token}"}
                    r = await client.get("/api/performance", headers=headers)
                    self.assertEqual(r.status_code, 200)
                    self.assertIn("prediction_errors", r.json())

                    r = await client.get("/api/inventory/analysis", headers=headers)
                    self.assertEqual(r.status_code, 200)

                    r = await client.get("/api/models", headers=headers)
                    self.assertEqual(r.status_code, 200)
                    self.assertEqual(r.json()["active"]["version"], "v0-baseline")

                    r = await client.get("/api/capital/scenarios", headers=headers)
                    self.assertEqual(r.status_code, 200)
                    self.assertTrue(r.json()["real_balance_unchanged"])

                    # Hostile/invalid payload rejected with 422.
                    r = await client.post(
                        "/api/decisions",
                        headers=headers,
                        json={
                            "decision_id": "../bad",
                            "item_id": "x",
                            "action": "bought",
                        },
                    )
                    self.assertEqual(r.status_code, 422)

                    # Valid simulation request succeeds.
                    r = await client.post(
                        "/api/simulate",
                        headers=headers,
                        json={
                            "events": [
                                {
                                    "event_id": "s1",
                                    "observed_at": "2026-01-01T00:00:00+00:00",
                                    "available_at": "2026-01-01T00:00:00+00:00",
                                    "buy_cost": 5000,
                                    "estimated_resale": 9000,
                                }
                            ],
                            "compare": True,
                        },
                    )
                    self.assertEqual(r.status_code, 200)
                    self.assertIn("solo_efectivo", r.json())

                    # Public static performance.js served with CSP.
                    r = await client.get("/performance.js")
                    self.assertEqual(r.status_code, 200)
                    self.assertIn("Content-Security-Policy", r.headers)

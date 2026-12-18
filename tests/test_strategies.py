"""Simulations, portfolios and HTTP isolation. Synthetic inputs only."""

import unittest
from datetime import UTC, datetime, timedelta

import httpx
from pydantic import ValidationError

from empire import calibration, discovery, portfolio, simulation
from empire.adapters import Fixtures
from empire.domain import Evidence, Search, Settings
from empire.intelligence import Intelligence, OpenAI
from empire.survival import conditional
from tests import test_api, test_prediction
from tests.prediction_demo import sample, synthetic
from tests.test_engine import DEMO


def event(day, kind, item, amount, **kwargs):
    return {
        "known_at": f"2025-01-{day:02d}T12:00:00Z",
        "kind": kind,
        "item": item,
        "amount": amount,
    } | kwargs


def history():
    return {
        "origin": "sintético",
        "trace": "fixture-1",
        "capital": 10000,
        "commission_bps": 1000,
        "events": [
            event(1, "offer", "a", 5000, target=9000, category="Muebles"),
            event(2, "fill", "a", 4800, fees=200),
            event(3, "offer", "b", 3000, target=5000, category="muebles"),
            event(4, "fill", "b", 3000),
            event(5, "mark", "b", 1200),
            event(6, "repair", "a", 500),
            event(7, "sell", "a", 4000, fees=100),
            event(8, "offer", "c", 1000, target=5000, category="Arte"),
        ],
    }


class ReplayTests(unittest.TestCase):
    def run_case(self, changes=None):
        data = simulation.Replay.model_validate(history() | (changes or {}))
        return simulation.compare(data)["results"]

    def test_inventory_and_fees(self):
        base, _, diverse, _ = self.run_case()
        self.assertEqual(base["locked"], 3000)
        self.assertEqual(base["realized"], -2000)
        self.assertEqual(base["losses"], -2000)
        self.assertEqual(base["fees"], 700)
        self.assertEqual(base["cash"], 5000)
        self.assertEqual(base["unfilled"], 1)
        self.assertEqual(base["stock"]["b"]["mark"], 1200)
        self.assertEqual(diverse["cash"], 8000)
        self.assertEqual(diverse["locked"], 0)
        self.assertEqual(diverse["buys"], 1)

    def test_reinvestment(self):
        events = history()["events"][:2] + [
            event(3, "sell", "a", 10000),
            event(4, "offer", "x", 11000, target=16000, category="Arte"),
            event(5, "fill", "x", 11000),
        ]
        keep, reinvest, *_ = self.run_case({"events": events})
        self.assertEqual(keep["cash"], 14000)
        self.assertEqual(reinvest["cash"], 3000)
        self.assertEqual(reinvest["locked"], 11000)
        self.assertEqual(reinvest["sold"], 1)

    def test_reserve_and_deficit(self):
        self.assertEqual(self.run_case({"reserve": 8000})[0]["buys"], 0)
        events = history()["events"][:2] + [event(3, "repair", "a", 6000)]
        result = self.run_case({"events": events})[0]
        self.assertEqual(result["deficit"], 1000)
        self.assertEqual(result["realized"], 0)

    def test_prefix_independent_of_future(self):
        complete = self.run_case()
        for i in range(1, len(history()["events"])):
            prefix = self.run_case({"events": history()["events"][:i]})
            for a, b in zip(prefix, complete, strict=True):
                self.assertEqual(a["curve"], b["curve"][:i])

    def test_no_fill_or_price_above_cap(self):
        events = history()["events"][:2]
        events[1]["fees"] = 201
        self.assertEqual(self.run_case({"events": events})[0]["buys"], 0)
        self.assertEqual(self.run_case({"events": events[:1]})[0]["buys"], 0)

    def test_invalid_or_contradictory(self):
        events = history()["events"]
        for invalid in [
            events[1:],
            events[::-1],
            events + events[-1:],
            events + [event(9, "sell", "a", 100)],
            events + [event(10, "mark", "b", -1)],
            [events[0] | {"target": True}],
            [events[0] | {"known_at": "2020-04-04"}],
            [events[0] | {"sold_later": True}],
        ]:
            with self.assertRaises(ValidationError):
                self.run_case({"events": invalid})


class AllocationTests(unittest.TestCase):
    offer = staticmethod(test_prediction.PortfolioTests.offer)

    def test_cumulative_limits_and_holding(self):
        options = [
            self.offer(str(i), 3000, 2000)
            | {
                "product": ("observado", "audio", "a", "b", ""),
                "exposure": {"category": 5000, "product": 2500},
                "risk_penalty": 0.2,
            }
            for i in range(3)
        ]
        for cap in (
            {"category_limit": 10000},
            {"product_limit": 6000},
            {"risk_budget": 900},
            {"category_limits": {"audio": {"product_limit": 6500}}},
        ):
            plan = portfolio.allocate(
                options, 20000, Settings(**cap, holding_daily=10, stress_percent=60)
            )
            self.assertEqual(plan["cost"], 3000)
            self.assertEqual(plan["risk_amount"], 600)
            self.assertGreater(plan["holding"], 0)
            self.assertEqual(plan["expected"], 1000 - plan["holding"])
            self.assertEqual(plan["stress"], -1000 - plan["holding"])
        self.assertEqual(
            portfolio.allocate(options, 20000, Settings(risk_budget=0))["picks"], []
        )

    def test_late_diversification_counterexample(self):
        from tests.benchmark_phase4 import edge_case

        bounded, exact = edge_case()
        self.assertGreater(exact, bounded)

    def test_exact_comparison(self):
        options = [self.offer(str(i), 1000 + i * 10, 500 + i * 40) for i in range(14)]
        exact = portfolio.allocate(options, 12000, Settings(), exact=True)
        approx = portfolio.allocate(options, 12000, Settings())
        self.assertTrue(approx["approximate"])
        self.assertFalse(exact["approximate"])
        self.assertGreaterEqual(exact["utility"], approx["utility"])
        with self.assertRaises(ValueError):
            portfolio.allocate(options * 2, 12000, Settings(), exact=True)

    def test_price_association_needs_matched_evidence(self):
        now = datetime.now(UTC)
        rows = [
            Evidence(
                verified=True,
                sale_id=f"{i}_{j}",
                sold_at=now - timedelta(days=i * 7 + 1),
                amount=5000 + i**2 * 100,
            )
            for i in range(9)
            for j in range(3)
        ]
        a = ("observado", "arte", "a")
        b = ("observado", "libros", "b")
        changes = portfolio.correlations({a: rows, b: rows}, now)
        self.assertEqual(portfolio.association(changes, a, b), {"weeks": 8, "r": 0.5})
        self.assertIsNone(
            portfolio.association(
                portfolio.correlations({a: rows, b: rows[:-1]}, now), a, b
            )
        )
        self.assertIsNone(portfolio.association({a: dict.fromkeys(range(12), 0)}, a, a))
        offers = [
            self.offer(str(i), 1000, 800, str(i)) | {"product": p}
            for i, p in enumerate([a, b])
        ]
        self.assertLess(
            portfolio.allocate(offers, 5000, Settings(), changes=changes)["utility"],
            portfolio.allocate(offers, 5000, Settings())["utility"],
        )

    def test_rotation_when_category_dominates(self):
        a, b, c = [
            Search(category=cat, query=term)
            for cat, term in [("Muebles", "a"), ("Muebles", "b"), ("Libros", "c")]
        ]
        recent = [discovery.key(a), discovery.key(b)]
        self.assertEqual(
            discovery.select([a, b, c], {}, 10000, 0, 20, recent=recent), c
        )
        self.assertNotEqual(
            discovery.select(
                [a, b, c], {discovery.key(c): 9999}, 10000, 0, 20, recent=recent
            ),
            c,
        )

    def test_residual_conditional_evidence(self):
        r = conditional(sample(), 3)
        self.assertEqual(r["units"], 16)
        self.assertEqual(r["events"], 6)
        self.assertEqual(r["horizons"]["7"]["probability"], 0.125)
        self.assertIsNone(conditional(sample(), 26)["horizons"]["7"])

    def test_regularization_outliers_and_unknown(self):
        case = {
            "price": 5000,
            "cost": 6000,
            "base": 2000,
            "identity": ["observado", "arte", "b", "x", "y"],
            "strategy": "margen",
            "platform": "ebay",
            "condition": "nuevo",
            "profit": 100000,
        }
        model = calibration.fit([case])
        self.assertEqual(len(model), 9)
        self.assertGreater(calibration.predict(model, case), 2000)
        self.assertLess(calibration.predict(model, case), 3000)
        self.assertEqual(calibration.predict({}, case), 2000)


class CommercialAPI(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = test_api.API.asyncSetUp

    async def test_authenticated_json_only(self):
        for path in ("models", "decisions", "capital", "simulate"):
            url = "/api/" + path
            self.assertEqual((await self.client.post(url, json={})).status_code, 401)
            self.assertEqual(
                (
                    await self.client.post(url, headers=self.headers, content="{}")
                ).status_code,
                415,
            )
            result = await self.client.post(
                url, headers=self.headers, json={"secret": "private"}
            )
            self.assertEqual(result.status_code, 422)
            self.assertNotIn("private", result.text)

    async def test_isolation_and_scenarios(self):
        self.client.headers.update(self.headers)
        store = self.app.state.monitor.store
        with store.connection() as db:
            synthetic(db)
        await self.client.post("/api/scan")

        def dump():
            with store.connection() as db:
                return list(db.iterdump())

        before = dump()
        result = await self.client.post("/api/simulate", json=history())
        self.assertTrue(result.json()["simulation"])
        self.assertEqual(len(result.json()["results"]), 4)
        prices = (
            await self.client.post("/api/capital", json={"amount": 3000000})
        ).json()
        self.assertEqual(
            [x["cash"] for x in prices],
            [10000, 25000, 50000, 100000, 200000, 500000, 1000000, 3000000],
        )
        self.assertFalse(prices[0]["portfolios"])
        self.assertEqual(prices[-1]["portfolios"]["sintético"]["gap"], 0)
        self.assertEqual(prices[-1]["portfolios"]["sintético"]["units"], 1)
        self.assertEqual(before, dump())

    async def test_nonprintable_notes_rejected(self):
        result = await self.client.post(
            "/api/decisions",
            headers=self.headers,
            json={
                "prediction": 1,
                "kind": "discard",
                "reason": "pago\u0000falso",
                "request": "n",
            },
        )
        self.assertEqual(result.status_code, 422)

    async def test_decisions_and_models(self):
        self.client.headers.update(self.headers)
        await self.client.post("/api/scan")
        cmd = {
            "kind": "discard",
            "prediction": 1,
            "request": "test",
            "reason": "No procede",
        }
        self.assertEqual(
            (await self.client.post("/api/decisions", json=cmd)).status_code, 200
        )
        self.assertEqual(
            (
                await self.client.post("/api/decisions", json=cmd | {"reason": "otro"})
            ).status_code,
            409,
        )
        cmd = {"kind": "evaluate", "revision": 1, "version": 1, "reason": "Comprobar"}
        self.assertIsNone(
            (await self.client.post("/api/models", json=cmd)).json()["candidate"]
        )
        for bad in [{"version": 10**30}, {"experimental": 1}, {"kind": "promote"}]:
            self.assertEqual(
                (await self.client.post("/api/models", json=cmd | bad)).status_code, 422
            )

    async def test_ai_invalid_output_usage_retained(self):
        store = self.app.state.monitor.store
        cfg = Settings(ai="openai", ai_budget=100)
        for i, tokens in enumerate((55, -1)):

            def provider(req, count=tokens):
                return httpx.Response(
                    200, json={"usage": {"total_tokens": count}, "choices": []}
                )

            ai = Intelligence(store, OpenAI("local", httpx.MockTransport(provider)))
            item = Fixtures(DEMO)._read()[0]
            item.description = f"Producto con embalaje disponible {i}"
            await ai.enrich([item], cfg)
        data = store.dashboard()
        self.assertEqual(data["ai_stats"]["tokens"], 55)
        self.assertEqual(data["ai_stats"]["failures"], 2)
        self.assertEqual(data["ai_unreported"], 1)

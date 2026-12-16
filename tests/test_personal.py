import json
import tempfile
import unittest
from pathlib import Path

from empire.sources import configured, preflight
from empire.storage import Store


class Personal(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root / "sample.db", initial_minimum=1000)

    def test_isolated_export(self):
        env = {"RESALE_OBSERVE": "1"}
        self.assertFalse(configured(env, None, self.store).files)
        path = self.root / "export.json"
        env["RESALE_WALLAPOP_JSON"] = str(path)
        row = {
            "external_id": "a",
            "title": "Mesa",
            "description": "Madera",
            "category": "Mobiliario",
            "created": "2025-01-01T00:00:00Z",
            "updated": "2025-01-02T00:00:00Z",
            "price": 1200,
            "currency": "EUR",
            "state": "disponible",
        }
        path.write_text(json.dumps([row]))
        self.assertEqual(preflight(env, self.store)["wallapop"]["activas"], 1)
        path.write_text(json.dumps([row, row]))
        with self.assertRaises(ValueError):
            preflight(env, self.store)
        with self.assertRaises(ValueError):
            configured(env | {"RESALE_EBAY_MODE": "sandbox"}, None, self.store)

    def test_pool_budget_and_fallback(self):
        import asyncio

        import httpx

        from empire.domain import Settings
        from empire.intelligence import Extraction, InvalidExtraction
        from empire.providers import Plan, Pool

        self.store.configure(Settings(ai="providers"))
        plan = Plan(
            routes=[
                {
                    "provider": name,
                    "model": "test",
                    "daily": 1,
                    "consent": "sin_cargos_verificado",
                }
                for name in ("nvidia", "groq")
            ]
        )
        calls = []

        def reply(request):
            self.assertNotIn(b"user@example.com", request.content)
            calls.append(request.url.host)
            if len(calls) == 1:
                return httpx.Response(429)
            fields = dict.fromkeys(Extraction.model_fields)
            fields["photo_quality"] = "no evaluada"
            return httpx.Response(
                200,
                json={
                    "usage": {"total_tokens": 12},
                    "choices": [{"message": {"content": json.dumps(fields)}}],
                },
            )

        pool = Pool(
            self.store,
            plan,
            {"RESALE_AI_GROQ": "test", "RESALE_AI_NVIDIA": "test"},
            httpx.MockTransport(reply),
        )
        self.assertEqual(asyncio.run(pool.extract("user@example.com", None))[1], 12)
        with self.assertRaises(InvalidExtraction):
            asyncio.run(pool.extract("retry", None))
        self.assertEqual(calls, ["integrate.api.nvidia.com", "api.groq.com"])
        plan.routes[0].consent = "pago_autorizado"
        with self.assertRaises(ValueError):
            Pool(self.store, plan, {})
        plan.paid = True
        plan.routes = plan.routes[:1]
        plan.routes[0].maximum_cents = 1
        self.assertIsNone(
            Pool(self.store, plan, {"RESALE_AI_NVIDIA": "test"}).book(plan.routes[0])
        )

    def test_recipient(self):
        import asyncio

        import httpx

        from empire.adapters import DeliveryError, Telegram

        def respond(req):
            self.assertTrue(req.url.path.endswith("/getChat"))
            return httpx.Response(200, json={"ok": True, "result": {"id": 12}})

        transport = httpx.MockTransport(respond)
        asyncio.run(Telegram("1:test", "12", transport).check_recipient())
        with self.assertRaises(DeliveryError):
            asyncio.run(Telegram("1:test", "13", transport).check_recipient())

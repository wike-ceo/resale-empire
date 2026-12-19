import json
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

import httpx

from empire.adapters import Fixtures
from empire.domain import Settings
from empire.intelligence import Extraction, Intelligence, OpenAI, rules
from empire.storage import Store
from tests.test_engine import DEMO


class IntelligenceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.store = Store(
            Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))) / "data.db"
        )
        self.cfg = Settings(ai="openai", ai_budget=5, ai_reserve=5, ai_daily=1)
        self.store.configure(self.cfg)
        self.item = Fixtures(DEMO)._read()[0]
        self.item.description = "Se entrega con funda y caja. Revisar la pantalla."
        self.item.image_url = "https://i.ebayimg.com/images/a/photo.jpg"
        self.answer = dict.fromkeys(Extraction.model_fields)
        self.answer.update(
            model="inexistente", accessory="funda", photo_quality="revisar"
        )

    async def test_mock_openai_cache_and_budget(self):
        calls = []

        def handler(req):
            calls.append(json.loads(req.content))
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": json.dumps(self.answer)}}],
                    "usage": {"total_tokens": 127},
                },
            )

        provider = OpenAI(secrets.token_urlsafe(40), httpx.MockTransport(handler))
        ai = Intelligence(self.store, provider)
        await ai.enrich([self.item], Settings())
        self.assertFalse(calls)
        await ai.enrich([self.item], self.cfg)
        await ai.enrich([self.item], self.cfg)
        await ai.enrich(
            [
                self.item.model_copy(
                    update={"description": "Otra descripción larga y diferente"}
                )
            ],
            self.cfg,
        )
        self.assertEqual(len(calls), 1)
        self.assertNotIn("ebayimg", str(calls))
        self.store.ingest([self.item])
        data = self.store.dashboard()
        self.assertEqual(
            data["ai_stats"],
            {"calls": 1, "tokens": 127, "reserved": 5, "hits": 1, "failures": 0},
        )
        self.assertEqual(
            data["rows"][0]["value"]["suggestions"], {"accessory": "funda"}
        )

    async def test_photo_consent_and_no_price_fields(self):
        calls = []

        def respond(req):
            calls.append(req.content)
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(self.answer | {"price": 80})
                            }
                        }
                    ],
                    "usage": {"total_tokens": 100},
                },
            )

        ai = Intelligence(
            self.store, OpenAI(secrets.token_urlsafe(32), httpx.MockTransport(respond))
        )
        await ai.enrich([self.item], self.cfg.model_copy(update={"ai_photos": True}))
        self.assertIn(b"ebayimg", calls[0])
        self.assertEqual(self.store.dashboard()["ai_stats"]["failures"], 1)
        self.store.ingest([self.item])
        self.assertEqual(self.store.dashboard()["rows"][0]["value"]["estimate"], 21000)

    async def test_rules_and_risk_only(self):
        self.item.title = "Sony PS5 Slim 512 GB usado"
        self.assertEqual(rules(self.item)["variant"], "512gb")
        provider = AsyncMock()
        provider.name = "mock"
        ai = Intelligence(self.store, provider)
        await ai.enrich([self.item], self.cfg)
        provider.extract.assert_not_awaited()
        self.item.title = "Consola"
        provider.extract.return_value = (
            Extraction(**(self.answer | {"defect": "Revisar la pantalla"})),
            101,
        )
        await ai.enrich([self.item], self.cfg)
        self.assertEqual(self.store.ingest([self.item]), [])
        self.assertEqual(
            self.store.dashboard()["rows"][0]["value"]["confidence"], "baja"
        )

    async def test_photo_restrictions_and_diagnostics(self):
        from security import photo_url, redact_config

        for address in (
            "http://i.ebayimg.com/p.jpg",
            "https://i.ebayimg.com.evil.example/p.jpg",
            "https://cdn.wallapop.com/a/../p.jpg",
            "https://i.ebayimg.com/p.jpg?private=1",
            "https://cdn.wallapop.com/p.svg",
        ):
            with self.assertRaises(ValueError):
                photo_url(address)
        for key in (
            "RESALE_OPENAI_KEY",
            "RESALE_EBAY_PRODUCTION_ID",
            "RESALE_EBAY_SANDBOX_SECRET",
            "RESALE_CHAT_ID",
        ):
            self.assertEqual(redact_config({key: "private"})[key], "[REDACTED]")

import asyncio
import secrets
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock

import httpx

from empire.adapters import Fixtures
from empire.discovery import plan, select
from empire.domain import Search, Settings, State
from empire.ebay import Browse, Unavailable
from empire.fleet import Fleet, Snapshot
from empire.monitor import Monitor
from empire.storage import Store
from tests.test_engine import DEMO


def result(number="123456789012"):
    return {
        "title": "Consola usada",
        "price": {"currency": "EUR", "value": "120.10"},
        "itemId": f"v1|{number}|0",
        "legacyItemId": number,
        "buyingOptions": ["FIXED_PRICE"],
        "itemWebUrl": f"https://www.ebay.es/itm/item/{number}?tracking=1",
        "itemCreationDate": (datetime.now(UTC) - timedelta(days=1)).isoformat(),
        "categories": [
            {"categoryName": "Juegos", "categoryId": "2"},
            {"categoryName": "Consolas", "categoryId": "123"},
        ],
        "image": {"imageUrl": "https://i.ebayimg.com/images/g/mock/s-l225.jpg"},
        "shippingOptions": [{"shippingCost": {"currency": "EUR", "value": "7.50"}}],
        "watchCount": 7,
    }


class FleetTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))) / "test.db"
        self.store = Store(path, initial_minimum=1000)
        self.search = Search(
            query="Consola", category="Consolas", category_id="123", interval=5
        )
        self.cfg = Settings(
            searches=[self.search], minimum=1000, discovery=False, browse_interval=20
        )
        self.store.configure(self.cfg)
        self.requests = []

    def connector(self, replies, mode="production"):
        def handler(req):
            self.requests.append(req)
            if req.method == "POST":
                self.assertEqual(req.url.path, "/identity/v1/oauth2/token")
                self.assertIn(b"grant_type=client_credentials", req.content)
                self.assertTrue(req.headers["Authorization"].startswith("Basic "))
                return httpx.Response(
                    200, json={"access_token": "test", "expires_in": 7200}
                )
            self.assertEqual(req.url.path, "/buy/browse/v1/item_summary/search")
            self.assertEqual(req.headers["Authorization"], "Bearer test")
            self.assertEqual(req.headers["X-EBAY-C-MARKETPLACE-ID"], "EBAY_ES")
            reply = replies.pop(0)
            return (
                reply
                if isinstance(reply, httpx.Response)
                else httpx.Response(200, json=reply)
            )

        api = Browse(
            mode, "app", secrets.token_urlsafe(24), httpx.MockTransport(handler)
        )
        self.addAsyncCleanup(api.client.aclose)
        return api

    async def test_real_request_contract_and_cash(self):
        response = {"total": 1, "itemSummaries": [result()]}
        api = self.connector([response, response])
        rows, partial = await api.search(self.search, self.cfg, 50000)
        self.assertFalse(partial)
        self.assertEqual(rows[0].price, 12010)
        self.assertEqual(rows[0].delivery, 750)
        self.assertEqual(rows[0].favorites, 7)
        self.assertEqual(rows[0].url, "https://www.ebay.es/itm/123456789012")
        await api.search(self.search, self.cfg, 10000)
        self.assertEqual(len(self.requests), 3)
        req = self.requests[-1]
        self.assertEqual(req.url.host, "api.ebay.com")
        self.assertEqual(req.url.params["sort"], "newlyListed")
        self.assertEqual(req.url.params["category_ids"], "123")
        self.assertIn("price:[10.00..87.00]", req.url.params["filter"])
        self.assertIn("487.00", self.requests[1].url.params["filter"])
        self.assertNotIn("test", str(req.url))

    async def test_sandbox_and_quota_recovery(self):
        api = self.connector(
            [
                httpx.Response(429, headers={"Retry-After": "120"}),
                {"total": 1, "itemSummaries": [result()]},
            ],
            "sandbox",
        )
        with self.assertRaises(Unavailable) as rejected:
            await api.search(self.search, self.cfg, 50000)
        self.assertEqual(rejected.exception.wait, 120)
        rows, _ = await api.search(self.search, self.cfg, 50000)
        self.assertEqual(rows[0].origin, "sandbox")
        self.assertIsNone(rows[0].url)
        self.assertTrue(
            all(r.url.host == "api.sandbox.ebay.com" for r in self.requests)
        )
        with self.assertRaises(ValueError):
            Browse("production", None, None)

    async def test_invalid_and_partial_never_infer_sale(self):
        other = result("987654321000")
        api = self.connector(
            [
                {"total": 1, "itemSummaries": [result()]},
                {
                    "total": 3,
                    "itemSummaries": [other],
                    "next": "https://untrusted.invalid/",
                },
                {"total": 2},
                {"total": 0, "warnings": [{}]},
                {"total": 0},
            ]
        )
        first, _ = await api.search(self.search, self.cfg, 50000)
        self.store.ingest(Snapshot(first, set(), query=self.search))
        later, truncated = await api.search(self.search, self.cfg, 50000)
        self.assertTrue(truncated)
        self.store.ingest(Snapshot(later, set(), query=self.search, partial=truncated))
        for _ in range(2):
            with self.assertRaises(Unavailable):
                await api.search(self.search, self.cfg, 50000)
        self.assertEqual(len(self.store.history(first[0].external_id)), 1)
        empty, _ = await api.search(self.search, self.cfg, 50000)
        self.store.ingest(Snapshot(empty, set(), query=self.search))
        row = self.store.history(first[0].external_id)[0]
        self.assertEqual(row["state"], State.UNKNOWN)
        self.assertEqual(row["previous_state"], State.AVAILABLE)
        self.assertIsNone(row["sale_price"])

    async def test_independent_coverage_and_no_duplicate_alerts(self):
        another = Search(query="portátil")
        item = Fixtures(DEMO)._read()[0]
        item.feed = "browse"
        item.updated = datetime.now(UTC)
        for search in [self.search, another]:
            self.store.ingest(Snapshot([item], set(), query=search))
        self.store.ingest(Snapshot([], set(), query=self.search))
        self.assertEqual(
            self.store.history(item.external_id)[0]["state"], State.AVAILABLE
        )
        self.assertEqual(len(self.store.dashboard()["alerts"]), 1)
        self.store.ingest(Snapshot([], set(), query=another))
        self.assertEqual(
            self.store.history(item.external_id)[0]["state"], State.UNKNOWN
        )

    async def test_parallel_sources_and_partial_failure(self):
        a, b = AsyncMock(), AsyncMock()
        entered = asyncio.Event()

        async def first():
            await asyncio.wait_for(entered.wait(), 1)
            return Fixtures(DEMO)._read()

        async def second():
            entered.set()
            raise ConnectionError("private")

        a.fetch.side_effect = first
        b.fetch.side_effect = second
        fleet = Fleet(self.store, {"demo": a, "wallapop": b})
        monitor = Monitor(self.store, fleet)
        with self.assertLogs("empire.monitor"):
            await monitor.scan()
        self.assertEqual(monitor.count, 7)
        data = self.store.dashboard()
        self.assertNotIn("private", str(data))
        self.assertEqual(sum(r["failures"] for r in data["connectors"]), 1)
        a.fetch.side_effect = ConnectionError()
        b.fetch.side_effect = None
        b.fetch.return_value = []
        with self.assertLogs("empire.monitor"):
            await monitor.scan()
        self.assertEqual(len(self.store.history("demo-0")), 1)
        b.fetch.return_value = [
            Fixtures(DEMO)
            ._read()[0]
            .model_copy(update={"external_id": "wallapop_1", "platform": "wallapop"})
        ]
        a.fetch.side_effect = None
        a.fetch.return_value = []
        await monitor.scan()
        self.assertIsNone(monitor.error)
        self.assertEqual(self.store.history("demo-0")[0]["state"], State.UNKNOWN)

    async def test_persistent_rate_limits_and_backoff(self):
        api = self.connector([httpx.Response(429, headers={"Retry-After": "600"})])
        self.store.configure(self.cfg.model_copy(update={"browse_daily": 1}))
        fleet = Fleet(self.store, {}, api)
        await fleet.fetch()
        self.assertTrue(fleet.errors)
        with self.store.connection() as db:
            db.execute("UPDATE browse_calls SET stamp=stamp-1000")
        other = Fleet(Store(self.store.path), {}, api)
        await other.fetch()
        self.assertTrue(other.skipped)
        self.store.configure(self.cfg)
        await other.fetch()
        self.assertTrue(other.skipped)
        self.assertEqual(len(self.requests), 2)

    async def test_resource_allocation(self):
        main = Search(query="A")
        trial = Search(query="B", experimental=True)
        jobs = [main, trial]
        self.assertEqual(
            sum(select(jobs, {}, 1000, i, 25) == trial for i in range(20)), 5
        )
        self.assertEqual(plan(Settings(discovery=False), [], "production"), [])
        self.assertTrue(plan(Settings(), [], "production"))
        self.assertIsNone(select([trial], {}, 1000, 1, 0))

    async def test_old_browse_result_cannot_alert(self):
        item = Fixtures(DEMO)._read()[0]
        item.feed = "browse"
        item.updated = datetime.now(UTC) - timedelta(days=2)
        self.store.ingest([item])
        self.assertEqual(self.store.dashboard()["alerts"], [])
        self.assertEqual(self.store.dashboard()["total"], 0)
        self.assertEqual(len(self.store.history(item.external_id)), 1)
        item.updated = datetime.now(UTC)
        self.store.ingest([item])
        self.assertEqual(self.store.dashboard()["total"], 1)
        self.assertEqual(len(self.store.history(item.external_id)), 2)

    async def test_autonomous_sandbox_no_queries(self):
        self.store.configure(Settings(discovery=True))
        api = self.connector([{"total": 1, "itemSummaries": [result()]}], "sandbox")
        monitor = Monitor(self.store, Fleet(self.store, {}, api))
        await monitor.scan()
        self.assertEqual(monitor.count, 1)
        data = self.store.dashboard()
        self.assertEqual(data["browse_usage"], 1)
        self.assertEqual(data["rows"][0]["item"]["origin"], "sandbox")
        self.assertEqual(data["connectors"][0]["items"], 1)
        self.assertEqual(data["connectors"][0]["failures"], 0)
        self.assertNotEqual(data["rows"][0]["value"]["confidence"], "alta")
        self.assertFalse(data["alerts"])
        self.assertTrue(self.requests[-1].url.params["q"])

    async def test_old_export_does_not_replace_browse_or_block_other_rows(self):
        api = self.connector([{"total": 1, "itemSummaries": [result()]}])
        rows, _ = await api.search(self.search, self.cfg, 50000)
        self.store.ingest(Snapshot(rows, set(), query=self.search))
        current = rows[0]
        old = current.model_copy(
            update={
                "feed": "file",
                "price": 15000,
                "updated": current.updated - timedelta(hours=1),
            }
        )
        other = old.model_copy(update={"external_id": "ebay_123456780000"})
        source = AsyncMock()
        source.fetch.return_value = [old, other]
        monitor = Monitor(self.store, Fleet(self.store, {"ebay": source}))
        await monitor.scan()
        self.assertIsNone(monitor.error)
        self.assertEqual(len(self.store.history(current.external_id)), 1)
        self.assertEqual(self.store.history(current.external_id)[0]["price"], 12010)
        self.assertEqual(self.store.history(other.external_id)[0]["price"], 15000)

    async def test_stale_file_isolated_before_merge(self):
        items = Fixtures(DEMO)._read()
        self.store.ingest(items)
        stale = items[0].model_copy(
            update={"updated": items[0].updated - timedelta(seconds=1)}
        )
        source, healthy = AsyncMock(), AsyncMock()
        source.fetch.return_value = [stale]
        healthy.fetch.return_value = [
            items[1].model_copy(
                update={
                    "external_id": "wallapop_1",
                    "platform": "wallapop",
                    "sales": [],
                }
            )
        ]
        monitor = Monitor(
            self.store, Fleet(self.store, {"demo": source, "wallapop": healthy})
        )
        with self.assertLogs("empire.monitor"):
            await monitor.scan()
        self.assertIn("demo", monitor.error)
        self.assertEqual(len(self.store.history("wallapop_1")), 1)
        self.assertEqual(len(self.store.history(items[0].external_id)), 1)

    async def test_auto_discovery_to_alert_with_authorized_history(self):
        import json

        from empire.maintenance import import_sales

        self.store.configure(Settings(minimum=1000))
        file = self.store.path.with_suffix(".json")
        file.write_text(
            json.dumps(
                [
                    {
                        "platform": "ebay",
                        "origin": "observado",
                        "category": "Consolas",
                        "brand": "Acme",
                        "model": "X",
                        "condition": "Usado",
                        "currency": "EUR",
                        "sale": {
                            "sale_id": f"test{i}",
                            "sold_at": datetime.now(UTC).isoformat(),
                            "verified": True,
                            "days": 7,
                            "amount": 21000,
                        },
                    }
                    for i in range(3)
                ]
            )
        )
        import_sales(self.store, file)
        sample = result() | {"title": "Acme X", "condition": "Usado"}
        api = self.connector([{"total": 1, "itemSummaries": [sample]}])
        notifier = AsyncMock()
        monitor = Monitor(self.store, Fleet(self.store, {}, api), notifier)
        await monitor.scan()
        self.assertIsNone(monitor.error)
        self.assertEqual(self.requests[-1].url.params["q"], "acme x")
        report = self.store.dashboard()
        self.assertFalse(report["discovery"][0]["search"]["experimental"])
        self.assertEqual(report["discovery"][0]["search"]["query"], "acme x")
        (alert,) = report["alerts"]
        self.assertEqual(alert["detail"]["confidence"], "alta")
        self.assertEqual(alert["cost"], 13560)
        self.assertEqual(alert["margin"], 7440)
        self.assertEqual(alert["delivery"], "sent")
        notifier.send.assert_awaited_once()
        message = notifier.send.await_args.args[1]
        for field in (
            alert["url"],
            sample["image"]["imageUrl"],
            "Prioridad",
            "7.0 días",
            "74.40 €",
            "3 ventas",
        ):
            self.assertIn(field, message)

    async def test_recover_after_unauthorized_and_reject_duplicate_rows(self):
        api = self.connector(
            [
                httpx.Response(401),
                {"total": 2, "itemSummaries": [result(), result()]},
                {"total": 0},
            ]
        )
        for _ in range(2):
            with self.assertRaises(Unavailable):
                await api.search(self.search, self.cfg, 50000)
        self.assertEqual(await api.search(self.search, self.cfg, 50000), ([], False))
        self.assertEqual(sum(r.method == "POST" for r in self.requests), 2)

"""One real monitor cycle per mocked Browse page, including quota persistence."""

import unittest

import httpx

from empire import discovery
from empire.domain import Search
from empire.fleet import Fleet
from empire.monitor import Monitor
from empire.storage import Store
from tests import test_fleet
from tests.test_capital import op


def page(start=0, size=50, total=120):
    rows = [
        test_fleet.result(str(200000000000 + i)) for i in range(start, start + size)
    ]
    for row in rows:
        row["seller"] = {"username": "private-seller"}
    return {"offset": start, "total": total, "itemSummaries": rows}


class Paging(unittest.IsolatedAsyncioTestCase):
    setUp = test_fleet.FleetTests.setUp
    connector = test_fleet.FleetTests.connector

    async def cycle(self, api, failed=False):
        with self.store.connection() as db:
            db.execute("UPDATE browse_calls SET stamp=stamp-360")
            db.execute("UPDATE connectors SET next_try=0")
        # Simulate a process restart, without resetting cursor or budget.
        monitor = Monitor(Store(self.store.path), Fleet(self.store, {}, api))
        if failed:
            with self.assertLogs("empire.monitor"):
                await monitor.scan()
            self.assertTrue(monitor.error)
        else:
            await monitor.scan()
            self.assertIsNone(monitor.error)
        result = self.store.dashboard()
        self.assertNotIn("private-seller", str(result))
        return result

    async def test_complete_walk_counts_and_quota(self):
        first = page()
        first["next"] = "https://example.invalid/ignore"
        api = self.connector([first, page(50), page(100, 20)])
        for visible, cursor in [(50, 50), (100, 100), (120, 0)]:
            data = await self.cycle(api)
            p = data["coverage"][0]
            self.assertTrue(p["partial"])
            self.assertEqual(p["unique_items"], visible)
            self.assertEqual(p["cursor"], cursor)
            self.assertEqual(data["total"], visible)
            self.assertEqual(p["runs"], data["browse_usage"])
        self.assertEqual(
            [r.url.params["offset"] for r in self.requests[1:]], ["0", "50", "100"]
        )
        self.assertTrue(all(r.url.host == "api.ebay.com" for r in self.requests))
        self.assertEqual(p["sample_fraction"], 1)
        self.assertEqual(len(self.store.history("ebay_200000000001")), 1)
        self.assertEqual(data["rows"][0]["value"]["demand"]["seller_hhi"], 1)

    async def test_retry_preserves_cursor(self):
        api = self.connector([page(), httpx.Response(503), page(), page(50)])
        await self.cycle(api)
        for _ in range(2):
            data = await self.cycle(api, failed=True)
            self.assertEqual(data["coverage"][0]["cursor"], 50)
            self.assertEqual(data["total"], 50)
        self.assertEqual((await self.cycle(api))["total"], 100)

    async def test_reset_after_cash_change(self):
        api = self.connector([page(), page(0, 1, 1)])
        await self.cycle(api)
        self.store.movement(op(0, "available", 30000))
        data = await self.cycle(api)
        request = self.requests[-1]
        self.assertEqual(request.url.params["offset"], "0")
        self.assertIn("287.00", request.url.params["filter"])
        self.assertEqual(data["coverage"][0]["unique_items"], 1)
        self.assertFalse(data["alerts"])
        self.assertIsNone(self.store.history("ebay_200000000002")[0]["sale_price"])

    async def test_cap_and_stalled_page(self):
        api = self.connector([page(), page(50), page(), page() | {"offset": 50}])
        self.store.configure(self.cfg.model_copy(update={"browse_pages": 2}))
        await self.cycle(api)
        p = (await self.cycle(api))["coverage"][0]
        self.assertTrue(p["capped"])
        self.assertEqual(p["unique_items"], 100)
        self.assertEqual(p["cursor"], 0)
        self.store.configure(self.cfg)
        await self.cycle(api)
        p = (await self.cycle(api))["coverage"][0]
        self.assertTrue(p["capped"])
        self.assertEqual(p["unique_items"], 50)
        self.assertEqual(p["cursor"], 0)

    def test_priority_and_aging(self):
        old = Search(query="old", interval=60)
        new = Search(query="new", interval=60)
        jobs = [old, new]
        a, b = map(discovery.key, jobs)
        self.assertEqual(
            discovery.select(jobs, {a: 900, b: 920}, 1000, 0, 20, {b: 3}), new
        )
        self.assertEqual(
            discovery.select(jobs, {a: 600, b: 920}, 1000, 0, 20, {b: 3}), old
        )
        self.assertEqual(
            discovery.select(jobs, {a: 900, b: 980}, 1000, 0, 20, {b: 3}), old
        )

"""Private read models, compatible migrations and boundaries of the new panel."""

import os
import secrets
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import httpx
from pydantic import ValidationError

from empire import panel, statement
from empire.adapters import Fixtures
from empire.alerts import Favorite
from empire.domain import Listing
from empire.ebay import listing
from empire.finance import Conflict
from empire.maintenance import copy_database
from empire.storage import Store
from empire.web import create_app
from tests.test_capital import op
from tests.test_engine import DEMO
from tests.test_fleet import result


class Panel(unittest.TestCase):
    def setUp(self):
        self.home = Path(
            self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))
        )
        self.store = Store(self.home / "book.db")
        self.rows = Fixtures(DEMO)._read()
        self.store.ingest(self.rows)

    def ledger(self, **params):
        with self.store.connection() as db:
            return statement.report(db, statement.Report(**params))

    def test_global_inventory_and_journal(self):
        for i in range(26):
            self.store.movement(op(i, "buy", 100, f"manual-{i:02}"))
        self.store.movement(op(26, "sell", 110, "manual-00"))
        query = panel.StockPage
        first = self.store.stock_page(query())
        self.assertEqual(len(first["inventory"]), 24)
        self.assertTrue(first["more"])
        matches = self.store.stock_page(query(term="MANUAL 00", mode="sold"))
        self.assertEqual([r["item"] for r in matches["inventory"]], ["manual-00"])
        self.assertEqual(matches["inventory"][0]["profit"], 10)
        self.assertFalse(matches["more"])
        self.assertFalse(
            self.store.stock_page(query(term="manual-00", mode="open"))["inventory"]
        )
        second = self.store.stock_page(query(page=2, mode="open"))
        self.assertEqual(len(second["inventory"]), 1)
        self.assertFalse(second["more"])
        self.assertEqual(
            self.ledger(term="MANUAL 00", size=1, page=2)["rows"][0]["kind"], "buy"
        )
        self.assertEqual(self.ledger(kind="sell")["count"], 1)
        board = self.store.dashboard()
        for actual, expected in zip(
            first["inventory"], board["inventory"], strict=True
        ):
            for field in (
                "item",
                "cost",
                "title",
                "events",
                "step_id",
                "break_even",
                "potential",
            ):
                self.assertEqual(actual[field], expected[field])

    def test_return_and_resale(self):
        for rev, (action, n) in enumerate(
            [
                ("buy", 5000),
                ("repair", 1000),
                ("sell", 5500),
                ("return", 5500),
                ("maintenance", 250),
                ("sell", 6800),
            ]
        ):
            self.store.movement(op(rev, action, n, "manual"))
        rows = self.ledger()
        self.assertEqual(rows["series"][-1]["profit"], 550)
        self.assertEqual(rows["series"][-1]["locked"], 0)
        self.assertEqual(rows["series"][-1]["units"], 0)
        self.assertEqual(self.ledger(result="loss")["rows"][0]["profit"], -500)
        self.assertEqual(self.ledger(kind="return")["rows"][0]["profit"], 500)
        self.assertEqual(self.ledger(platform="manual", term="MANUAL")["count"], 6)
        self.assertEqual(rows["income"] - rows["spending"], 550)
        self.assertEqual(
            rows["series"][-1]["cash"], self.store.dashboard()["capital"]["available"]
        )

    def test_snapshot_and_redaction(self):
        for rev in range(7):
            self.store.movement(
                op(rev, "available", 12345 + rev, request=f"hidden-{rev}")
            )
        first = self.ledger(size=4)
        self.store.movement(op(7, "buy", 1000, "additional"))
        rest = self.ledger(page=2, size=4, through=first["through"])
        self.assertEqual(len(rest["rows"]), 3)
        self.assertEqual(
            [r["seq"] for r in first["rows"] + rest["rows"]], list(range(7, 0, -1))
        )
        self.assertNotIn("hidden-", str(first))
        self.assertEqual(first["series"][-1]["profit"], 0)
        self.assertEqual(first["income"] + first["spending"], 0)

    def test_stage_after_restart_and_restore(self):
        self.store.movement(op(0, "buy", 8000, "unit"))
        stage = self.store.dashboard()["inventory"][0]
        with self.store.connection() as db:
            panel.change(
                db,
                panel.Step(
                    item="unit",
                    stage="preparado",
                    revision=1,
                    previous=stage["step_id"],
                ),
            )
        with self.store.connection() as db:
            panel.mark_read(
                db, panel.Receipt(through=self.store.dashboard()["summary"]["latest"])
            )
        self.store.favorite(Favorite(item="demo-0", enabled=True))
        copy_database(self.store.path, self.home / "copy")
        copy_database(self.home / "copy", self.home / "new", restore=True)
        for path in [self.store.path, self.home / "new"]:
            restored = Store(path).dashboard()
            self.assertEqual(restored["inventory"][0]["stage"], "preparado")
            self.assertEqual(restored["summary"]["unread"], 0)
            self.assertEqual(restored["favorites"][0]["item"], "demo-0")
            self.assertEqual(restored["capital"]["revision"], 1)

    def test_concurrent_stages_no_double_write(self):
        self.store.movement(op(0, "buy", 8000, "unit"))
        stage = self.store.dashboard()["inventory"][0]

        def update(name):
            try:
                with self.store.connection() as db:
                    panel.change(
                        db,
                        panel.Step(
                            item="unit",
                            stage=name,
                            revision=1,
                            previous=stage["step_id"],
                        ),
                    )
                return 1
            except Conflict:
                return 0

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(update, ["en reparación", "preparado"])), 1)
        self.assertEqual(self.ledger()["count"], 1)

    def test_cannot_invent_sale_or_return(self):
        self.store.movement(op(0, "buy", 8000, "unit"))
        unit = self.store.dashboard()["inventory"][0]
        for label in ["vendido", "liquidado", "devuelto"]:
            with self.assertRaises(Conflict), self.store.connection() as db:
                panel.change(
                    db,
                    panel.Step(
                        item="unit", stage=label, revision=1, previous=unit["step_id"]
                    ),
                )
        self.store.movement(op(1, "sell", 9000, "unit"))
        self.store.movement(op(2, "return", 9000, "unit"))
        self.assertEqual(self.store.dashboard()["inventory"][0]["stage"], "devuelto")

    def test_transaction_aborted_if_stage_fails(self):
        with (
            patch(
                "empire.panel.record_step", side_effect=sqlite3.OperationalError("disk")
            ),
            self.assertRaises(sqlite3.OperationalError),
        ):
            self.store.movement(op(0, "buy", 2000, "item"))
        self.assertEqual(self.ledger()["count"], 0)
        self.assertEqual(Store(self.store.path).dashboard()["capital"]["open"], 0)

    def test_unread_independent_from_transport(self):
        first = self.store.dashboard()
        latest = first["summary"]["latest"]
        for read in (True, True, False):
            with self.store.connection() as db:
                panel.mark_read(db, panel.Receipt(event=latest, read=read))
            with self.store.connection() as db:
                events = panel.inbox(db, panel.Inbox(unread=True, text="portatil"), 90)[
                    "items"
                ]
            self.assertEqual(len(events), int(not read))
            self.assertEqual(self.store.dashboard()["queue"], first["queue"])

    def test_category_choices_are_independent_of_the_current_page(self):
        result = self.store.dashboard(
            size=1, filters=panel.Filters(term="not-in-fixtures")
        )
        self.assertEqual(result["rows"], [])
        self.assertEqual(
            result["listing_categories"], sorted({item.category for item in self.rows})
        )

    def test_search_before_pagination(self):
        row = self.rows[-1]
        self.store.favorite(Favorite(item=row.external_id, enabled=True))
        result = self.store.dashboard(
            size=1, filters=panel.Filters(favorite=True), rows_only=True
        )
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["rows"][0]["item"]["external_id"], row.external_id)
        self.assertNotIn("seller_ref", result["rows"][0]["item"])

    def test_filter_unknown_not_zero(self):
        self.assertEqual(
            self.store.dashboard(filters=panel.Filters(probability=0))["total"], 0
        )
        self.assertEqual(
            self.store.dashboard(filters=panel.Filters(verified=True))["total"], 0
        )
        self.assertEqual(
            self.store.dashboard(filters=panel.Filters(term="portatil", maximum=11999))[
                "total"
            ],
            0,
        )
        self.assertEqual(
            self.store.dashboard(filters=panel.Filters(term="portatil", minimum=12000))[
                "total"
            ],
            1,
        )

    def test_sliced_values_match_full_values(self):
        for order in [
            "new",
            "margin",
            "risk",
            "sales",
            "confidence",
            "liquidity",
            "probability",
            "days",
            "daily",
            "cost",
            "drop",
            "roi",
            "score",
        ]:
            full = self.store.dashboard(order=order)
            part = self.store.dashboard(order=order, rows_only=True)
            self.assertEqual(part, {"rows": full["rows"], "total": full["total"]})

    def test_browse_location_and_safe_gallery(self):
        row = result()
        photo = {"imageUrl": "https://i.ebayimg.com/path/mock.webp"}
        row.update(
            itemLocation={"city": "Madrid"},
            additionalImages=[
                None,
                {},
                row["image"],
                photo,
                photo,
                {"imageUrl": "https://other.invalid/file.jpg"},
            ],
        )
        sample = listing(row, True)
        self.assertEqual(sample.location, "Madrid")
        self.assertEqual(sample.photos, [photo["imageUrl"]])
        self.assertIsNone(sample.url)

    def test_bad_inputs(self):
        for payload in [
            {"minimum": 100, "maximum": 1},
            {"ids": ["abc"] * 5},
            {"roi": float("inf")},
            {"risk": "unexpected"},
            {"ids": ["x/y"]},
        ]:
            with self.assertRaises(ValidationError):
                panel.Filters(**payload)
        with self.assertRaises(ValidationError):
            panel.Receipt(event=1, through=3)
        with self.assertRaises(ValidationError):
            statement.Report(start="2026-03-03", end="2026-01-30")
        for bad in [
            "javascript:alert(1)",
            "https://cdn.wallapop.com.evil.example/p.png",
            "data:text/html,test",
        ]:
            with self.assertRaises(ValidationError):
                Listing.model_validate(self.rows[0].model_dump() | {"photos": [bad]})


class PanelHTTP(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        root = Path(
            self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))
        )
        self.token, self.feed = secrets.token_urlsafe(34), secrets.token_urlsafe(34)
        self.enterContext(
            patch.dict(
                os.environ,
                RESALE_TOKEN=self.token,
                RESALE_FEED_TOKEN=self.feed,
                RESALE_DB=str(root / "db"),
                RESALE_FIXTURES=str(DEMO),
                RESALE_EBAY_MODE="off",
                RESALE_TELEGRAM_ENABLED="0",
                RESALE_OPENAI_KEY="",
                RESALE_EBAY_CSV="",
                RESALE_WALLAPOP_JSON="",
            )
        )
        self.app = create_app()
        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self.app), base_url="http://localhost"
            )
        )
        self.headers = {"Authorization": "Bearer " + self.token}

    async def test_boundaries(self):
        for method, path in [
            ("POST", "statement"),
            ("POST", "stock-page"),
            ("POST", "inbox"),
            ("PUT", "stock-stage"),
            ("PUT", "read"),
        ]:
            for token in ("", self.feed):
                response = await self.client.request(
                    method,
                    "/api/" + path,
                    json={},
                    headers={"Authorization": "Bearer " + token},
                )
                self.assertEqual(response.status_code, 401)
            cross = await self.client.request(
                method,
                "/api/" + path,
                json={},
                headers=self.headers | {"Origin": "https://other.invalid"},
            )
            self.assertEqual(cross.status_code, 403)
        self.assertEqual(
            (
                await self.client.get(
                    "/api/dashboard?filters=invalid", headers=self.headers
                )
            ).status_code,
            422,
        )

    async def test_public_category_tree(self):
        result = await self.client.get("/categories.json")
        self.assertEqual(result.status_code, 200)
        tree = result.json()
        paths = {node["path"] for node in tree}
        self.assertEqual(len(paths), len(tree))
        self.assertGreater(len(tree), 300)
        self.assertIn("Coleccionismo", paths)
        self.assertTrue(any(path.count(" · ") >= 2 for path in paths))
        for node in tree:
            self.assertTrue(node["id"].isdigit())
            if " · " in node["path"]:
                self.assertIn(node["path"].rsplit(" · ", 1)[0], paths)

    async def test_assets_and_csp(self):
        for js in ("areas", "reports", "shell", "explore"):
            r = await self.client.get(f"/{js}.js")
            self.assertEqual(r.status_code, 200)
            self.assertIn("script-src 'self'", r.headers["content-security-policy"])
            self.assertNotIn("unsafe-inline", r.headers["content-security-policy"])
            self.assertNotIn(self.token, r.text)
        self.assertNotEqual(
            (await self.client.get("/security.py", headers=self.headers)).status_code,
            200,
        )

    async def test_virtual_cutoff_and_empty_book(self):
        event = {
            "event_id": "v1",
            "available_at": "2025-03-01T10:00:00Z",
            "observed_at": "2025-03-01T10:00:00Z",
            "category": "Audio",
            "buy_cost": 1200,
            "estimated_resale": 4000,
            "actual_resale": 5000,
            "actual_days": 10,
            "fill_probability": 1,
            "sale_probability": 1,
            "score": 99,
        }
        before = await self.client.post("/api/statement", json={}, headers=self.headers)
        for cutoff, closed in [("03", False), ("18", True)]:
            answer = await self.client.post(
                "/api/simulate",
                json={"events": [event], "as_of": f"2025-03-{cutoff}T12:00:00Z"},
                headers=self.headers,
            )
            self.assertEqual(answer.status_code, 200)
            result = answer.json()
            self.assertEqual(len(result["curve"]), 1 + int(closed))
            self.assertEqual(len(result["stock"]), int(not closed))
            if not closed:
                self.assertNotIn("5000", str(result["trades"]))
        after = await self.client.post("/api/statement", json={}, headers=self.headers)
        self.assertEqual(before.json(), after.json())

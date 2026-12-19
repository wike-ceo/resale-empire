import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from empire.adapters import Fixtures
from empire.domain import Settings
from empire.finance import Conflict, Movement
from empire.maintenance import copy_database
from empire.storage import SCHEMA, Store
from tests.test_engine import DEMO


def op(revision, kind, amount, item=None, request=None):
    action = {"kind": kind, "amount": amount}
    if item is not None:
        action["item"] = item
    return Movement(
        request_id=request or f"op{revision}", revision=revision, action=action
    )


class Ledger(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        self.store = Store(self.home / "book.db")
        self.items = Fixtures(DEMO)._read()

    def test_adjustment_and_realized_result(self):
        self.store.movement(op(0, "initial", 65000))
        self.assertEqual(self.store.dashboard()["capital"]["available"], 50000)
        self.store.movement(op(1, "available", 40000))
        self.assertEqual(
            Store(self.store.path).dashboard()["capital"]["initial"], 65000
        )
        buy = op(2, "buy", 10000, "watch")
        self.assertEqual(self.store.movement(buy), self.store.movement(buy))
        expense = op(3, "expense", 2000, "watch")
        self.store.movement(expense)
        self.store.movement(expense)
        self.assertEqual(self.store.dashboard()["capital"]["invested"], 12000)
        self.assertEqual(self.store.dashboard()["capital"]["available"], 28000)
        self.assertEqual(self.store.dashboard()["capital"]["profit"], 0)
        sale = op(4, "sell", 11000, "watch")
        self.store.movement(sale)
        self.store.movement(sale)
        self.store.movement(op(5, "available", 12345))
        report = Store(self.store.path).dashboard()
        self.assertEqual(
            report["capital"],
            {
                "initial": 65000,
                "available": 12345,
                "invested": 0,
                "profit": -1000,
                "recovered": 11000,
                "open": 0,
                "closed": 1,
                "revision": 6,
            },
        )
        self.assertEqual(report["inventory"][0]["daily"], -1000)
        self.assertEqual(len(report["journal"]), 6)
        for action in ("buy", "expense", "sell"):
            with self.assertRaises(Conflict):
                self.store.movement(op(6, action, 100, "watch"))
        with self.assertRaises(Conflict):
            self.store.movement(op(6, "available", 456, request="op0"))

    def test_concurrent_spend_and_rollback(self):
        def attempt(item):
            try:
                self.store.movement(op(0, "buy", 39000, item, item))
                return True
            except Conflict:
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(attempt, ("a", "b"))), 1)
        with self.assertRaises(Conflict):
            self.store.movement(op(1, "buy", 20000, "c"))
        self.assertEqual(len(self.store.dashboard()["inventory"]), 1)
        self.assertEqual(self.store.dashboard()["capital"]["available"], 11000)

    def test_adaptive_cash_and_thresholds(self):
        self.store.configure(Settings(reserve=2000, other=100))
        self.store.movement(op(0, "available", 15399))
        self.assertFalse(self.store.ingest(self.items))
        self.assertEqual(self.store.dashboard()["limits"]["maximum"], 11999)
        self.assertEqual(self.store.dashboard(mode="opportunity")["total"], 0)
        self.assertEqual(self.store.dashboard()["total"], 7)
        self.store.movement(op(1, "available", 15400))
        self.assertEqual(self.store.dashboard(mode="opportunity")["total"], 1)
        self.assertEqual(len(self.store.ingest(self.items)), 1)
        self.store.movement(op(2, "available", 0))
        self.assertTrue(self.store.dashboard()["limits"]["suspended"])
        self.assertEqual(self.store.dashboard(mode="in_range")["total"], 0)
        self.store.configure(Settings(adaptive=False))
        self.assertEqual(self.store.dashboard()["limits"]["maximum"], 48700)
        self.assertFalse(self.store.dashboard(mode="opportunity")["rows"])
        self.store.movement(op(3, "available", 50000))
        for cfg in [
            Settings(min_profit=7701),
            Settings(min_roi_bps=5790),
            Settings(budget=13299),
            Settings(minimum=12001),
            Settings(maximum=11999),
        ]:
            self.store.configure(cfg)
            self.assertEqual(self.store.dashboard(mode="opportunity")["total"], 0)
        self.store.configure(Settings(min_profit=7700, min_roi_bps=5789))
        self.assertEqual(self.store.dashboard(mode="opportunity")["total"], 1)
        self.store.movement(op(4, "buy", 12000, "demo-0"))
        self.assertEqual(self.store.dashboard(mode="opportunity")["total"], 0)

    def test_migration_retention_backup(self):
        path = self.home / "legacy.db"
        with closing(sqlite3.connect(path)) as db:
            db.executescript(SCHEMA)
            db.execute("INSERT INTO config VALUES(1,?)", ('{"budget":31000}',))
            db.execute(
                "INSERT INTO listings VALUES(?,?)",
                ("demo-0", self.items[0].model_dump_json()),
            )
            db.execute(
                "INSERT INTO observations(id,observed,state,price,present) VALUES('demo-0','2000-01-01','disponible',10000,1)"
            )
            db.commit()
        book = Store(path)
        self.assertEqual(book.dashboard()["capital"]["initial"], 31000)
        self.assertEqual(len(book.history("demo-0")), 1)
        book.configure(Settings(retention=1))
        self.assertEqual(book.history("demo-0"), [])
        book.queue_enabled = True
        book.ingest(self.items)
        book.movement(op(0, "buy", 200, "a"))
        book.desired(True)
        snapshot = self.home / "copy.sqlite"
        target = self.home / "restored.db"
        copy_database(path, snapshot)
        book.movement(op(1, "sell", 300, "a"))
        with self.assertRaises(FileExistsError):
            copy_database(snapshot, path, restore=True)
        copy_database(snapshot, target, restore=True)
        restored = Store(target)
        self.assertFalse(restored.desired())
        self.assertEqual(restored.dashboard()["capital"]["invested"], 200)
        self.assertEqual(restored.dashboard()["queue"], {"cancelled": 1})
        self.assertEqual(book.dashboard()["capital"]["profit"], 100)
        self.assertEqual(len(restored.history("demo-0")), 1)

    def test_pagination_trends(self):
        self.items[0].favorites = 5
        self.store.ingest(self.items)
        self.items[0].price -= 100
        self.items[0].favorites = 12
        self.store.ingest(self.items)
        first = self.store.dashboard(size=2)
        second = self.store.dashboard(page=2, size=2)
        self.assertEqual(first["total"], 7)
        self.assertFalse(
            {x["item"]["external_id"] for x in first["rows"]}
            & {x["item"]["external_id"] for x in second["rows"]}
        )
        self.assertEqual(first["rows"][0]["value"]["change"], -100)
        self.assertEqual(first["rows"][0]["value"]["favorites_delta"], 7)
        self.assertEqual(self.store.history("demo-0", 2, 1)[0]["price"], 12000)

    def test_joint_adjustment_retry(self):
        edit = Movement(
            request_id="session",
            revision=0,
            action={"kind": "adjust", "initial": 34000, "available": 26000},
        )
        self.store.movement(edit)
        self.store.movement(edit)
        data = self.store.dashboard()
        self.assertEqual(len(data["journal"]), 1)
        self.assertEqual(data["journal"][0]["delta"], -24000)
        self.assertEqual(data["capital"]["initial"], 34000)
        self.assertEqual(data["capital"]["available"], 26000)
        self.assertEqual(data["capital"]["profit"], 0)

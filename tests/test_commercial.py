"""Generated cases in disposable databases, including the observed-source contract."""

import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from empire import calibration, cohorts, commercial
from empire.adapters import Fixtures
from empire.domain import Settings
from empire.finance import Conflict, Movement
from empire.maintenance import copy_database
from empire.storage import SCHEMA, V2, V3, Store
from tests.test_capital import op
from tests.test_engine import DEMO


class Book(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        self.store = Store(self.home / "book")
        self.base = Fixtures(DEMO)._read()[0]
        self.item = self.base.model_copy(
            deep=True,
            update={
                "origin": "observado",
                "platform": "ebay",
                "external_id": "ebay_1",
                "model": "X",
                "brand": "A",
            },
        )
        now = datetime.now(UTC)
        for i, sale in enumerate(self.item.sales):
            sale.sold_at = now - timedelta(days=i + 1)

    def start(self):
        self.store.ingest([self.item])
        self.assertEqual(self.store.dashboard()["alerts"][0]["seq"], 1)

    def purchase(self, rev=0, seq=1, item="ebay_1", strategy="rápida"):
        return Movement(
            request_id=f"buy{rev}",
            revision=rev,
            action={
                "kind": "buy",
                "amount": 10000,
                "item": item,
                "prediction": seq,
                "strategy": strategy,
            },
        )

    def populate(self, count=20, change=False):
        for i in range(count):
            key = f"ebay_{i + 1}"
            self.store.ingest([self.item.model_copy(update={"external_id": key})])
            self.store.movement(self.purchase(2 * i, i + 1, key))
            self.store.movement(
                op(2 * i + 1, "sell", 12000 if change and i >= 15 else 20500, key)
            )

    def test_decisions_are_not_outcomes(self):
        self.start()
        self.store.queue_enabled = True
        for seq, kind in enumerate(("accept", "discard", "reopen")):
            cmd = commercial.Decision(
                request=f"decision_{seq}",
                prediction=1,
                kind=kind,
                reason="motivo de prueba",
                previous=seq,
            )
            self.store.decide(cmd)
            self.store.decide(cmd)
            report = self.store.dashboard()
            self.assertEqual(len(report["alerts"][0]["decisions"]), seq + 1)
            self.assertEqual(report["performance"]["selection"], {kind: 1})
            self.assertEqual(report["capital"]["revision"], 0)
            self.assertEqual(report["performance"]["personal"], 0)
            self.assertEqual(
                report["rows"][0]["value"]["opportunity"], kind != "discard"
            )
            if kind == "discard":
                with self.assertRaises(Conflict):
                    self.store.movement(self.purchase())
            with self.assertRaises(Conflict):
                self.store.decide(cmd.model_copy(update={"reason": "cambio"}))
        self.store.movement(self.purchase())
        with self.assertRaises(Conflict):
            self.store.decide(
                cmd.model_copy(
                    update={"request": "late", "kind": "discard", "previous": 3}
                )
            )

    def test_concurrent_decisions(self):
        self.start()

        def decide(kind):
            try:
                self.store.decide(
                    commercial.Decision(
                        request=kind, prediction=1, kind=kind, reason="operador"
                    )
                )
            except Conflict:
                return False
            return True

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(decide, ("accept", "discard"))), 1)

    def test_freeze_and_errors(self):
        self.start()
        original = self.store.dashboard()["alerts"][0]["original"]
        self.store.configure(Settings(shipping=2800))
        self.store.movement(self.purchase(strategy="equilibrada"))
        self.store.movement(op(1, "repair", 2000, "ebay_1"))
        self.store.movement(op(2, "maintenance", 500, "ebay_1"))
        self.store.movement(
            Movement(
                request_id="note",
                revision=3,
                action={"item": "ebay_1", "kind": "incident", "note": "caja rota"},
            )
        )
        self.store.ingest([self.item])
        report = Store(self.store.path).dashboard()
        self.assertEqual(report["alerts"][0]["original"], original)
        unit = report["inventory"][0]
        self.assertEqual(unit["target"], 21500)
        self.assertEqual(unit["break_even"], 13000)
        self.assertEqual(unit["events"][0]["note"], "caja rota")
        self.assertEqual(unit["marks"][0]["estimate"], 21000)
        self.assertEqual(unit["errors"]["purchase"], -2000)
        self.assertEqual(unit["errors"]["cost"], -800)
        self.assertIsNone(unit["errors"]["profit"])
        self.assertEqual(report["performance"]["open_linked"], 1)
        self.assertEqual(report["capital"]["available"], 37500)
        self.store.movement(op(4, "sell", 10000, "ebay_1"))
        report = self.store.dashboard()
        self.assertEqual(report["performance"]["profit"], -2500)
        self.assertEqual(report["performance"]["roi"], -20)
        self.assertEqual(report["performance"]["mae"], 10700)
        self.assertEqual(report["inventory"][0]["errors"]["sale"], -11500)
        self.assertEqual(report["performance"]["personal"], 1)
        for table in (
            "DELETE FROM predictions",
            "DELETE FROM journal",
            "DELETE FROM opportunities",
            "DELETE FROM purchases",
            "DELETE FROM models",
            "DELETE FROM model_changes",
        ):
            with (
                self.store.connection() as db,
                self.assertRaises(sqlite3.IntegrityError),
            ):
                db.execute(table)

    def test_missing_trigger_fails_closed(self):
        with self.store.connection() as db:
            db.execute("DROP TRIGGER freeze_predictions_UPDATE")
        with self.assertRaises(RuntimeError):
            Store(self.store.path)

    def test_discard_beats_inflight_retry(self):
        self.store.queue_enabled = True
        self.store.configure(Settings(notifications=True))
        self.start()
        self.assertEqual(len(self.store.pending()), 1)
        self.store.decide(
            commercial.Decision(
                request="decision", prediction=1, kind="discard", reason="No procede"
            )
        )
        self.store.delivered(1, 1, "pending")
        self.assertEqual(self.store.dashboard()["alerts"][0]["delivery"], "cancelled")

    def test_refund_full_only_and_resale(self):
        self.start()
        self.store.movement(self.purchase())
        self.store.movement(op(1, "sell", 8000, "ebay_1"))
        with self.assertRaises(Conflict):
            self.store.movement(op(2, "return", 7900, "ebay_1"))
        refund = op(2, "return", 8000, "ebay_1")
        self.assertEqual(self.store.movement(refund), self.store.movement(refund))
        report = self.store.dashboard()
        self.assertEqual(report["performance"]["personal"], 0)
        self.assertEqual(report["capital"]["profit"], 0)
        self.assertEqual(report["capital"]["available"], 40000)
        self.store.movement(op(3, "sell", 13000, "ebay_1"))
        self.assertEqual(self.store.dashboard()["performance"]["profit"], 3000)

    def test_unlinked_manual_sale_excluded(self):
        self.start()
        self.store.movement(op(0, "buy", 10000, "ebay_1"))
        self.store.movement(op(1, "sell", 20000, "ebay_1"))
        report = self.store.dashboard()
        self.assertIsNone(report["inventory"][0]["forecast"])
        self.assertEqual(report["performance"]["personal"], 0)

    def test_non_personal_never_trains(self):
        for origin, example in (
            ("sintético", self.base),
            ("sandbox", self.item.model_copy(update={"origin": "sandbox"})),
        ):
            store = Store(self.home / origin)
            store.ingest([example])
            data = store.dashboard()
            buy = self.purchase(
                item=example.external_id, seq=1 if data["alerts"] else None
            )
            store.movement(buy)
            store.movement(op(1, "sell", 20000, example.external_id))
            with store.connection() as db:
                self.assertEqual(calibration.training(db), [])
            self.assertEqual(
                store.dashboard()["performance"]["groups"][0]["origin"], origin
            )

    def test_trends_survive_weekly_returns(self):
        now = datetime.now(UTC)
        self.item.sales = [
            self.item.sales[0].model_copy(
                update={
                    "sale_id": str(i),
                    "amount": 21000 + i,
                    "sold_at": now - timedelta(days=i // 3 * 7 + 1),
                }
            )
            for i in range(27)
        ]
        self.start()
        report = self.store.dashboard()["analytics"]
        self.assertIsNotNone(report["trends"][0]["price_change"])

    def test_identity_change_and_crosspost(self):
        self.item.shared_ref = "shared"
        self.start()
        changed = self.item.model_copy(update={"model": "V2", "sales": []})
        self.store.ingest([changed])
        with self.assertRaises(Conflict):
            self.store.movement(self.purchase())
        self.store.ingest([self.item])
        self.store.movement(self.purchase())
        other = self.item.model_copy(update={"external_id": "other"})
        self.store.ingest([other])
        with self.assertRaises(Conflict):
            self.store.movement(op(1, "buy", 5000, "other"))
        self.assertEqual(self.store.dashboard()["capital"]["open"], 1)

    def test_rolls_back_after_writes(self):
        self.start()
        before = self.store.dashboard()["capital"]
        with self.store.connection() as db:
            db.execute(
                "CREATE TRIGGER fail BEFORE INSERT ON journal BEGIN SELECT RAISE(ABORT,'fallo'); END"
            )
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.movement(self.purchase())
        self.assertEqual(Store(self.store.path).dashboard()["capital"], before)
        with self.store.connection() as db:
            self.assertFalse(db.execute("SELECT * FROM purchases").fetchall())
            db.execute("DROP TRIGGER fail")
        self.store.movement(self.purchase())

    def test_migration_legacy_and_restore(self):
        path = self.home / "legacy"
        with closing(sqlite3.connect(path)) as db:
            db.executescript(SCHEMA)
            db.execute("INSERT INTO config VALUES(1,?)", ('{"budget":50000}',))
            for sql in (V2, V3, cohorts.EXTENSION):
                db.executescript(sql)
            db.execute(
                "INSERT INTO inventory(item,cost,bought) VALUES('legacy',3000,?)",
                (datetime.now(UTC).isoformat(),),
            )
            db.execute("UPDATE account SET available=47000")
            db.commit()
        self.store = Store(path)
        self.start()
        self.store.movement(self.purchase())
        self.store.desired(True)
        copy_database(path, self.home / "copy")
        copy_database(self.home / "copy", self.home / "restored", restore=True)
        recovered = Store(self.home / "restored")
        self.assertFalse(recovered.desired())
        dashboard = recovered.dashboard()
        self.assertEqual(dashboard["capital"]["invested"], 13000)
        self.assertEqual(len(dashboard["inventory"]), 2)
        self.assertIsNone(
            next(u for u in dashboard["inventory"] if u["item"] == "legacy")["forecast"]
        )
        with recovered.connection() as db:
            self.assertEqual(
                db.execute("SELECT * FROM commercial_schema").fetchone()[0], 1
            )
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_exposure_reacts_to_ledger(self):
        self.start()
        self.store.movement(self.purchase())
        other = self.item.model_copy(update={"external_id": "second"})
        self.store.ingest([other])
        self.store.configure(Settings(product_limit=23000))

        def second():
            return next(
                x["value"]
                for x in self.store.dashboard()["rows"]
                if x["item"]["external_id"] == "second"
            )

        self.assertEqual(second()["exposure"]["category"], 10000)
        self.assertFalse(second()["opportunity"])
        self.store.movement(op(1, "sell", 12500, "ebay_1"))
        self.assertTrue(second()["opportunity"])

    def test_liquidation_and_reduction_floor(self):
        now = datetime.now(UTC)
        r = {
            "frame": {"estimate": 22000, "days": 7, "price": 12000, "cost": 13300},
            "sold": None,
            "strategy": "margen",
            "amount": 12000,
            "bought": (now - timedelta(days=10)).isoformat(),
            "identity": ["observado", "audio"],
            "cost": 13000,
        }
        v = {
            "identity": tuple(r["identity"]),
            "estimate": 18000,
            "comparable_count": 5,
            "stability": 80,
            "risk": [],
        }
        plan = commercial.stock_plan(r, v, Settings(commission_bps=1000), now)
        self.assertEqual(plan["suggestion"], 18000)
        self.assertEqual(plan["break_even"], 15000)
        self.assertIsNone(
            commercial.stock_plan(r, v, Settings(min_profit=5000), now)["suggestion"]
        )
        r["bought"] = (now - timedelta(days=100)).isoformat()
        self.assertIn(
            "liquidación", commercial.stock_plan(r, v, Settings(), now)["note"]
        )

    def change(self, kind, version, revision=1, experimental=False):
        return self.store.change_model(
            calibration.ModelChange(
                kind=kind,
                version=version,
                revision=revision,
                experimental=experimental,
                reason="prueba registrada",
            )
        )

    def test_not_enough_and_version_control(self):
        self.assertIsNone(self.change("evaluate", 1)["candidate"])
        self.populate()
        data = self.store.dashboard()["models"]
        self.assertEqual(data["active"], 1)
        self.assertTrue(data["versions"][0]["report"]["qualified"])
        self.assertEqual(self.change("evaluate", 1)["candidate"], 2)
        self.change("activate", 2)
        self.store = Store(self.store.path)
        self.assertEqual(self.store.dashboard()["models"]["active"], 2)
        with self.assertRaises(Conflict):
            self.change("restore", 1)
        self.change("restore", 1, 2)
        self.store.ingest([self.item.model_copy(update={"external_id": "fresh"})])
        p = self.store.dashboard()["alerts"][0]["original"]["plans"]["rápida"]
        self.assertEqual(set(p["parallel"]), {"1", "2"})
        self.assertGreater(p["parallel"]["2"], p["parallel"]["1"])
        self.change("restore", 2, 3)
        self.store.movement(op(40, "return", 20500, "ebay_1"))
        self.assertEqual(self.store.dashboard()["models"]["active"], 1)
        with self.assertRaises(Conflict):
            self.change("activate", 2, 5, True)

    def test_deterioration_needs_experimental_consent(self):
        self.populate(change=True)
        result = self.store.dashboard()
        self.assertFalse(result["models"]["versions"][0]["report"]["qualified"])
        self.assertTrue(result["performance"]["drift"]["degraded"])
        self.assertTrue(result["performance"]["drift"]["shift"])
        with self.assertRaises(Conflict):
            self.change("activate", 2)
        self.change("activate", 2, experimental=True)

    def test_training_ignores_outcomes_not_known_at_cutoff(self):
        self.populate()
        with self.store.connection() as db:
            rows = calibration.training(db)
        rows[0]["sold"] = rows[-1]["sold"]
        model, stats = calibration.compare(rows, {}, "")
        self.assertEqual(stats["train"], 14)
        rows[0]["profit"] += 400000
        self.assertEqual(calibration.compare(rows, {}, "")[0], model)
        rows[-1]["profit"] += 400000
        self.assertEqual(calibration.compare(rows, {}, "")[0], model)
        self.assertFalse(calibration.compare(rows, {}, rows[-1]["sold"]))
        self.assertNotIn(rows[0]["item"], stats["train_ids"])

    def test_candidate_creation_failure_atomic(self):
        self.populate(19)
        key = "ebay_20"
        self.store.ingest([self.item.model_copy(update={"external_id": key})])
        self.store.movement(self.purchase(38, 20, key))
        with (
            patch("empire.calibration.propose", side_effect=RuntimeError),
            self.assertRaises(RuntimeError),
        ):
            self.store.movement(op(39, "sell", 20500, key))
        self.assertEqual(self.store.dashboard()["capital"]["open"], 1)
        self.store.movement(op(39, "sell", 20500, key))
        self.assertEqual(self.store.dashboard()["capital"]["closed"], 20)

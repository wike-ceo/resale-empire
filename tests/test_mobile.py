"""Shared Android/web invariants, no device or outside service required."""

import tempfile
import unittest
from pathlib import Path

from empire.adapters import Fixtures
from empire.domain import Settings
from empire.finance import Conflict
from empire.panel import Filters, Step, change
from empire.storage import Store
from tests.test_capital import op
from tests.test_engine import DEMO


class Mobile(unittest.TestCase):
    def setUp(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "mobile.db"
        self.store = Store(path)
        self.store.ingest(Fixtures(DEMO)._read())

    def test_settings_conflict(self):
        first = self.store.dashboard()
        self.assertEqual(first["mobile_version"], 1)
        settings = Settings(**first["settings"])
        self.store.configure(
            settings.model_copy(update={"minimum": 855}), first["settings_digest"]
        )
        with self.assertRaises(Conflict):
            self.store.configure(settings, first["settings_digest"])
        self.assertEqual(self.store.dashboard()["settings"]["minimum"], 855)

    def test_stage_and_review(self):
        item = self.store.dashboard()["rows"][0]["item"]["external_id"]
        self.store.movement(op(0, "buy", 100, item))
        board = self.store.dashboard(filters=Filters(unreviewed=True))
        self.assertNotIn(item, [r["item"]["external_id"] for r in board["rows"]])
        step = board["inventory"][0]["step_id"]
        cmd = Step(item=item, stage="en tránsito", revision=1, previous=step)
        with self.store.connection() as db:
            change(db, cmd)
        with self.store.connection() as db, self.assertRaises(Conflict):
            change(db, cmd)
        self.assertEqual(self.store.dashboard()["inventory"][0]["stage"], "en tránsito")

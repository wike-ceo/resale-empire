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
        row = dict(
            external_id="a",
            title="Mesa",
            description="Madera",
            category="Mobiliario",
            created="2025-01-01T00:00:00Z",
            updated="2025-01-02T00:00:00Z",
            price=1200,
            currency="EUR",
            state="disponible",
        )
        path.write_text(json.dumps([row]))
        self.assertEqual(preflight(env, self.store)["wallapop"]["activas"], 1)
        path.write_text(json.dumps([row, row]))
        with self.assertRaises(ValueError):
            preflight(env, self.store)
        with self.assertRaises(ValueError):
            configured(env | {"RESALE_EBAY_MODE": "sandbox"}, None, self.store)

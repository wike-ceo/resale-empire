"""Search results with nested taxonomy and legacy listings without photos."""

import unittest
from datetime import UTC, datetime

from empire import panel, wallapop
from empire.domain import Search
from tests.test_wallapop import row


class ListingCategories(unittest.TestCase):
    def test_taxonomy_and_first_photo(self):
        job = Search(query="libro", platform="wallapop")
        photo = "https://cdn.wallapop.com/img/test.jpg"
        item = wallapop.listing(
            row(
                created_at=1700000000,
                modified_at={"seconds": 1700000000200.0},
                images=[{"urls": {"big": photo + "?pictureSize=W640"}}],
                taxonomy=[
                    {"id": 10, "name": "Padre"},
                    {"id": 20, "name": "Hijo"},
                    {"id": 30, "name": "Nieto"},
                ],
            ),
            job,
        )
        self.assertEqual(item.updated.microsecond, 200000)
        self.assertEqual(item.image_url, photo)
        self.assertEqual(item.photos, [photo])
        self.assertEqual(item.category, "Hijo · Nieto")
        self.assertEqual(item.category_ids, ["10", "20", "30"])
        parent = panel.Filters(category="Padre", category_id="10")
        self.assertTrue(parent.includes(item, {}, datetime.now(UTC), set()))
        legacy = wallapop.listing(row(), job)
        self.assertIsNone(legacy.image_url)
        self.assertFalse(parent.includes(legacy, {}, datetime.now(UTC), set()))
        self.assertTrue(
            panel.Filters(category="Sin clasificar").includes(
                legacy, {}, datetime.now(UTC), set()
            )
        )

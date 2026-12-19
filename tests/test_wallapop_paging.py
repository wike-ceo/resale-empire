"""Verify pagination on simulated tabs without opening a browser."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from empire import wallapop
from empire.domain import Search, Settings
from empire.ebay import Unavailable
from tests.test_wallapop import row


def tab():
    page = MagicMock()
    page.is_closed.return_value = False
    page.route = AsyncMock()
    page.close = AsyncMock()
    page.goto = AsyncMock(return_value=SimpleNamespace(status=200))
    page.title = AsyncMock(return_value="Wallapop")
    page.get_by_text.return_value.first.is_visible = AsyncMock(return_value=True)
    page.get_by_text.return_value.first.click = AsyncMock()
    page.keyboard.press = AsyncMock()
    return page


def response(page, start, code=200):
    content = {
        "data": {"section": {"items": [row(i) for i in range(start, start + 40)]}},
        "meta": {"next_page": "more"},
    }
    event = page.expect_response.return_value.__aenter__.return_value
    reply = SimpleNamespace(status=code, json=AsyncMock(return_value=content))
    event.value = asyncio.sleep(0, result=reply)


class SearchPaging(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.browse = wallapop.Browse()
        self.a, self.b = tab(), tab()
        self.browse.context = SimpleNamespace(
            pages=[self.a], new_page=AsyncMock(return_value=self.b), close=AsyncMock()
        )
        self.browse.warm = AsyncMock(return_value=None)
        self.one = Search(query="uno", platform="wallapop")
        self.two = Search(query="dos", platform="wallapop")
        self.settings = Settings(searches=[self.one, self.two])

    async def fetch(self, job, offset):
        return await self.browse.page(job, self.settings, 50000, offset)

    async def test_next_page_after_interleaved_search(self):
        response(self.a, 0)
        _, first = await self.fetch(self.one, 0)
        response(self.b, 200)
        await self.fetch(self.two, 0)
        response(self.a, 40)
        _, second = await self.fetch(self.one, 40)
        self.assertEqual(second["offset"], 40)
        self.assertEqual(len(set(first["ids"] + second["ids"])), 80)
        self.a.goto.assert_awaited_once()
        self.assertNotIn("start=", self.a.goto.call_args.args[0])
        self.a.get_by_text.return_value.first.click.assert_awaited_once()
        self.b.get_by_text.return_value.first.click.assert_not_awaited()
        self.a.get_by_text.return_value.first.is_visible.return_value = False
        response(self.a, 80)
        _, third = await self.fetch(self.one, 80)
        self.assertEqual(third["offset"], 80)
        self.a.keyboard.press.assert_awaited_once_with("End")
        self.a.get_by_text.return_value.first.click.assert_awaited_once()
        response(self.a, 120, 403)
        with self.assertRaises(Unavailable) as error:
            await self.fetch(self.one, 120)
        self.assertEqual(error.exception.wait, 3600)
        self.a.close.assert_awaited_once()
        self.b.close.assert_not_awaited()
        self.browse.context.close.assert_not_awaited()
        await self.browse.aclose()
        self.assertFalse(self.browse.search_tabs)

    async def test_missing_tab_does_not_mislabel_the_first_page(self):
        response(self.a, 0)
        _, page = await self.fetch(self.one, 400)
        self.assertEqual(page["offset"], 0)
        self.a.get_by_text.return_value.first.click.assert_not_awaited()
        await self.browse.aclose()

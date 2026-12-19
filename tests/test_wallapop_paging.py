"""Verify pagination on simulated tabs without opening a browser."""

import asyncio
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from empire import pagination, wallapop
from empire.domain import Search, Settings
from empire.ebay import Unavailable
from empire.fleet import Fleet
from empire.monitor import Monitor
from empire.storage import Store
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
        self.assertEqual(len(set(third["ids"]) - set(first["ids"] + second["ids"])), 40)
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

    async def test_service_restart_reopens_each_search_at_its_first_page(self):
        directory = self.enterContext(
            tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        )
        path = Path(directory) / "restart.db"
        store = Store(path)
        store.configure(self.settings)
        monitor = Monitor(store, Fleet(store, {}, self.browse))
        for job, browser_tab in [(self.one, self.a), (self.two, self.b)]:
            for offset in (0, 40):
                response(browser_tab, offset)
                _, result = await self.fetch(job, offset)
                with store.connection() as db:
                    pagination.record(db, job, result, {}, set())
        await monitor.stop(shutdown=True)
        self.assertFalse(self.browse.search_tabs)

        reopened = Store(path)
        cfg = reopened.current()
        fresh = wallapop.Browse()
        a, b = tab(), tab()
        fresh.context = SimpleNamespace(
            pages=[a], new_page=AsyncMock(return_value=b), close=AsyncMock()
        )
        fresh.warm = AsyncMock(return_value=None)
        restarted = Monitor(reopened, Fleet(reopened, {}, fresh))
        for job, browser_tab in [(self.one, a), (self.two, b)]:
            signature = fresh.signature(job, cfg, 50000)
            with reopened.connection() as db:
                saved = pagination.resume(db, job, signature, cfg, time.time())
            self.assertEqual(saved, 80)
            response(browser_tab, 0)
            items, page = await fresh.page(job, cfg, 50000, saved)
            self.assertEqual((len(items), page["offset"]), (40, 0))
            browser_tab.goto.assert_awaited_once()
            self.assertIn("keywords=" + job.term, browser_tab.goto.call_args.args[0])
            browser_tab.keyboard.press.assert_not_awaited()
            browser_tab.get_by_text.return_value.first.click.assert_not_awaited()
            with reopened.connection() as db:
                pagination.record(db, job, page, {}, set())
                self.assertEqual(
                    pagination.resume(db, job, signature, cfg, time.time()), 40
                )
        await restarted.stop(shutdown=True)

    async def test_missing_tab_does_not_mislabel_the_first_page(self):
        response(self.a, 0)
        _, page = await self.fetch(self.one, 400)
        self.assertEqual(page["offset"], 0)
        self.a.get_by_text.return_value.first.click.assert_not_awaited()
        await self.browse.aclose()

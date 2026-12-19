"""No external traffic. Temporary SQLite and simulated search pages."""
import asyncio
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from empire import discovery, observation, sources, wallapop
from empire.domain import CategoryLimit, Search, Settings, State
from empire.ebay import Unavailable
from empire.monitor import Monitor
from empire.storage import Store


def row(i=1, **fields):
    return dict(id=str(i), title="Consola", web_slug=f"consola-{i}",
                price={"currency":"EUR", "amount":"120.10"},
                created_at=datetime.now(UTC).isoformat(), state="active") | fields


class WallapopTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))) / "lab.db"
        self.store = Store(self.path)
        observation.protect(self.store)
        self.job = Search(query="Consola", category="Consolas", platform="wallapop")
        self.cfg = Settings(searches=[self.job], discovery=False, minimum=1000)
        self.store.configure(self.cfg)
        self.env = {"RESALE_OBSERVE":"1", "RESALE_WALLAPOP_LIVE":"1"}
        self.fleet = sources.configured(self.env, None, self.store)
        self.source = self.fleet.browse

    def test_isolation(self):
        self.assertEqual(sources.database_path(self.env).name, "market.sqlite3")
        for change in ({"RESALE_OBSERVE":"0"}, {"RESALE_EBAY_MODE":"production"}):
            with self.assertRaises(ValueError):
                sources.configured(self.env | change, None, self.store)
        self.assertEqual(discovery.plan(self.cfg, [], "production"), [])
        self.assertEqual(Monitor(self.store, self.fleet).status()["ebay_mode"], "off")

    def test_budget(self):
        cfg = Settings(reserve=5000, category_limits={"consolas":CategoryLimit(minimum=1500)})
        self.assertEqual(wallapop.window(self.job, cfg, 50000), (1500,43700))
        self.assertEqual(wallapop.window(self.job, cfg, 0), (1500,cfg.maximum))

    def test_states(self):
        for raw, expected in [(None,State.UNKNOWN),("sold",State.SOLD),
                              ("reserved",State.RESERVED),("expired",State.WITHDRAWN)]:
            self.assertEqual(wallapop.state({"state":raw}),expected)

    def test_delays(self):
        for code, delay in ((429,7200),(401,900),(403,3600),(500,300)):
            with self.assertRaises(Unavailable) as error:
                wallapop.check(SimpleNamespace(status=code, headers={"retry-after":"7200"}))
            self.assertEqual(error.exception.wait,delay)

    def test_label(self):
        self.assertEqual(wallapop.label("Just a moment..."), "reto")
        self.assertEqual(wallapop.label("Access denied | Cloudflare"), "cf")
        self.assertEqual(wallapop.label("Wallapop"), "otro")
        self.assertEqual(wallapop.label(None), "otro")

    async def test_validation(self):
        rows = [row(),row(),row(2,price={"currency":"USD","amount":45}),
                row(3,price={"currency":"EUR","amount":0}),row(4,web_slug="../bad"),
                row(5,price={"currency":"EUR","amount":1})]
        self.source.capture = AsyncMock(return_value={
            "data": {"section": {"items": rows}}, "meta": {}})
        items, page = await self.source.page(self.job,self.cfg,50000,0)
        self.assertEqual([x.price for x in items],[12010])
        self.assertTrue(page["partial"])
        self.assertEqual(page["rejected"],3)
        self.assertFalse(items[0].price_confirmed)

    async def test_resume_and_dedup(self):
        self.source.capture = AsyncMock(return_value={
            "data": {"section": {"items": [row(i) for i in range(40)]}},
            "meta": {"next_page": "tok"}})
        monitor = Monitor(self.store,self.fleet)
        await monitor.scan()
        self.assertEqual(monitor.count,40,monitor.error)
        with self.store.connection() as db:
            db.execute("UPDATE browse_calls SET stamp=stamp-1000")
        other = sources.configured(self.env,None,Store(self.path))
        other.browse.capture = AsyncMock(return_value={
            "data": {"section": {"items": [row(1)]}}, "meta": {}})
        snapshot = await other.fetch()
        self.assertEqual(snapshot.page["offset"],40)
        other.store.ingest(snapshot)
        with other.store.connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM listings").fetchone()[0],40)
            self.assertEqual(db.execute("SELECT count(*) FROM journal").fetchone()[0],0)

    async def test_stop_after_denial(self):
        self.source.capture = AsyncMock(side_effect=Unavailable("acceso denegado",253402300799))
        await self.fleet.fetch()
        with self.store.connection() as db:
            db.execute("UPDATE browse_calls SET stamp=stamp-1000")
        other = sources.configured(self.env,None,Store(self.path))
        self.assertIsNone(other.schedule()[2])

    async def test_missing_cursor(self):
        self.source.capture = AsyncMock(return_value={
            "data": {"section": {"items": [row()]}}, "meta": {"next_page": "opaque"}})
        _,page = await self.source.page(self.job,self.cfg,50000,0)
        self.assertFalse(page["more"])
        self.source.capture = AsyncMock(return_value={"data": {}})
        with self.assertRaises(Unavailable):
            await self.source.page(self.job,self.cfg,50000,40)

    async def test_platform_quota(self):
        with self.store.connection() as db:
            db.execute("INSERT INTO browse_calls(query,stamp,experimental,term) VALUES('ebay',unixepoch(),0,'Consola')")
        self.assertEqual(self.fleet.schedule()[2].platform, "wallapop")
        self.assertIsNone(self.fleet.schedule()[2])

    async def test_capture_contract(self):
        tab = MagicMock()
        tab.goto = AsyncMock(return_value=SimpleNamespace(status=200))
        event = tab.expect_response.return_value.__aenter__.return_value
        response = SimpleNamespace(status=200, json=AsyncMock(return_value={"search_objects":[]}))
        event.value = asyncio.sleep(0, result=response)
        self.assertEqual(await wallapop.read_search(tab,"https://es.wallapop.com/lab"),
                         {"search_objects":[]})
        match = tab.expect_response.call_args.args[0]
        self.assertFalse(match(SimpleNamespace(url="https://invalid.test/api/v3/search")))
        tab.goto.return_value.status = 403
        tab.wait_for_function = AsyncMock(side_effect=Exception("sin reto"))
        tab.title = AsyncMock(return_value="Wallapop")
        with self.assertRaises(Unavailable):
            await wallapop.read_search(tab,"https://es.wallapop.com/lab")

    async def test_four_denials(self):
        for code in (401, 403):
            for stage in ("documento", "búsqueda"):
                tab = MagicMock()
                status = code if stage == "documento" else 200
                tab.goto = AsyncMock(return_value=SimpleNamespace(status=status))
                tab.wait_for_function = AsyncMock(side_effect=Exception("sin reto"))
                tab.title = AsyncMock(return_value="Wallapop")
                if status == 200:
                    event = tab.expect_response.return_value.__aenter__.return_value
                    event.value = asyncio.sleep(0, result=SimpleNamespace(status=code))
                with self.assertRaises(Unavailable) as error:
                    await wallapop.read_search(tab, "https://invalid.test/?private=secret")
                self.assertEqual(error.exception.wait, 900 if code == 401 else 3600)
                self.assertEqual(error.exception.reason, f"acceso denegado · {stage} · HTTP {code}")

    async def test_hard_block_marks_cloudflare(self):
        tab = MagicMock()
        tab.goto = AsyncMock(return_value=SimpleNamespace(status=403))
        tab.wait_for_function = AsyncMock(side_effect=Exception("sin reto"))
        tab.title = AsyncMock(return_value="Access denied | Cloudflare")
        with self.assertRaises(Unavailable) as error:
            await wallapop.read_search(tab, "https://es.wallapop.com/lab")
        self.assertEqual(error.exception.reason,
                         "acceso denegado · documento · HTTP 403 · cf")

    async def test_read_search_no_espera(self):
        tab = MagicMock()
        tab.goto = AsyncMock(return_value=SimpleNamespace(status=200))
        tab.wait_for_function = AsyncMock(side_effect=Exception("no deberia llamarse"))
        event = tab.expect_response.return_value.__aenter__.return_value
        event.value = asyncio.sleep(
            0,
            result=SimpleNamespace(status=200, json=AsyncMock(return_value={"search_objects": []})),
        )
        self.assertEqual(await wallapop.read_search(tab, "https://es.wallapop.com/lab"),
            {"search_objects": []})
        tab.wait_for_function.assert_not_awaited()

    async def test_challenge_stuck(self):
        tab = MagicMock()
        tab.goto = AsyncMock(return_value=SimpleNamespace(status=403))
        tab.wait_for_function = AsyncMock(side_effect=Exception("sin reto"))
        tab.title = AsyncMock(return_value="Just a moment...")
        with self.assertRaises(Unavailable) as error:
            await wallapop.read_search(tab, "https://es.wallapop.com/lab")
        self.assertEqual(error.exception.reason, "reto no resuelto · HTTP 403")
        self.assertEqual(error.exception.wait, 1800)

    async def test_diagnostic_survives_restart(self):
        context = MagicMock()
        context.pages = []
        context.new_page = AsyncMock(return_value=AsyncMock())
        context.close = AsyncMock()
        context.cookies = AsyncMock(return_value=[{"name": "cf_clearance"}])
        driver = MagicMock()
        driver.chromium.launch_persistent_context = AsyncMock(return_value=context)
        driver.stop = AsyncMock()
        stub = MagicMock()
        stub.async_playwright.return_value.start = AsyncMock(return_value=driver)
        with (
            patch.dict("sys.modules", {"playwright.async_api": stub}),
            patch("empire.wallapop.LADDER_FILE", self.path.parent / "escalon.txt"),
            patch("empire.wallapop.CONTEXT_DIR", self.path.parent / "perfil"),
            patch("empire.wallapop.monotonic", side_effect=[1.0, 1.125, 1.375]),
            patch("empire.wallapop.read_search", new=AsyncMock(
                side_effect=Unavailable("acceso denegado · búsqueda · HTTP 403", 3600)
            )),
        ):
            await self.fleet.fetch()
        context.new_page.assert_awaited_once()
        context.close.assert_not_awaited()
        driver.stop.assert_not_awaited()
        reopened = Store(self.path)
        with reopened.connection() as db:
            msg, until = db.execute(
                "SELECT error,next_try FROM connectors WHERE name='wallapop_live'"
            ).fetchone()
            self.assertEqual(
                msg,
                "acceso denegado · búsqueda · HTTP 403 · arranque 125 ms · consulta 250 ms",
            )
            self.assertGreater(until, 0)
            db.execute("UPDATE browse_calls SET stamp=0")
        self.assertIsNone(sources.configured(self.env, None, reopened).schedule()[2])

    def test_quota_stage(self):
        response = SimpleNamespace(status=429, headers={"retry-after": "7200"})
        with self.assertRaises(Unavailable) as error:
            wallapop.check(response, "búsqueda")
        self.assertEqual(error.exception.wait, 7200)
        self.assertEqual(error.exception.reason, "cuota · búsqueda · HTTP 429")

    async def test_old_denial_visible_after_restart(self):
        self.fleet.log("wallapop_live", 3594, 0, "acceso denegado", 253402300799, False)
        reopened = Store(self.path)
        connector = reopened.dashboard()["connectors"][0]
        self.assertTrue(connector["cooling"])
        self.assertEqual(connector["error"], "acceso denegado")
        self.assertEqual(connector["calls"], 1)
        self.assertIsNone(sources.configured(self.env, None, reopened).schedule()[2])

    async def test_routes(self):
        for method, host, allowed in (
            ("GET", "es.wallapop.com", True),
            ("POST", "es.wallapop.com", True),
            ("GET", "challenges.cloudflare.com", True),
            ("GET", "invalid.test", False),
            ("PUT", "es.wallapop.com", False),
        ):
            route = SimpleNamespace(
                request=SimpleNamespace(url=f"https://{host}/", method=method, resource_type="document"),
                abort=AsyncMock(), continue_=AsyncMock(),
            )
            await wallapop.restrict(route)
            self.assertEqual(route.continue_.await_count, int(allowed), (method, host))
            self.assertEqual(route.abort.await_count, int(not allowed), (method, host))
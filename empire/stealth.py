"""Persistent browser lifecycle and response handling for the read-only connector."""

import asyncio
import os
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from time import monotonic, time
from urllib.parse import urlsplit

from .ebay import Unavailable

HOME = "https://es.wallapop.com/"
CHALLENGE_BUDGET = 15000
PROFILE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ResaleEmpire"
CONTEXT_DIR = PROFILE / "perfil"
LADDER_FILE = PROFILE / "escalon.txt"
LADDER = (("msedge", False), ("chromium", True), (None, True))
EDGE_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0"
)
CHROME_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

INIT = r"""
(() => {
    const spoofed = new WeakSet();
    const native = Function.prototype.toString;
    Function.prototype.toString = function () {
        if (spoofed.has(this)) return 'function ' + (this.name || '') + '() { [native code] }';
        return native.call(this);
    };
    const define = (obj, prop, get) => {
        spoofed.add(get);
        try { Object.defineProperty(obj, prop, { get, configurable: true, enumerable: true }); } catch (e) {}
    };
    const ua = navigator.userAgent;
    const headless = !navigator.userAgentData || /HeadlessChrome/.test(ua);

    define(Navigator.prototype, 'webdriver', () => undefined);
    define(Navigator.prototype, 'languages', () => ['es-ES', 'es', 'en']);
    define(Navigator.prototype, 'hardwareConcurrency', () => 8);
    define(Navigator.prototype, 'deviceMemory', () => 8);
    define(Navigator.prototype, 'pdfViewerEnabled', () => true);
    define(Navigator.prototype, 'connection', () => ({ rtt: 50, downlink: 10, effectiveType: '4g', saveData: false, onchange: null }));

    const names = ['PDF Viewer', 'Chrome PDF Viewer', 'Chromium PDF Viewer'];
    const mk = (n) => ({ name: n, filename: 'internal-pdf-viewer', description: 'Portable Document Format', length: 1, item: () => ({ type: 'application/pdf' }), namedItem: () => ({ type: 'application/pdf' }) });
    const plugins = names.map(mk);
    plugins.item = (i) => plugins[i] || null;
    plugins.namedItem = (n) => plugins.find((p) => p.name === n) || null;
    plugins.refresh = () => {};
    define(Navigator.prototype, 'plugins', () => plugins);
    define(Navigator.prototype, 'mimeTypes', () => {
        const list = [{ type: 'application/pdf', suffixes: 'pdf', description: 'Portable Document Format' }];
        list.item = (i) => list[i] || null;
        list.namedItem = () => list[0];
        return list;
    });

    const stub = window.chrome || {};
    define(window, 'chrome', () => stub);
    stub.runtime = {
        id: undefined,
        connect: () => ({ postMessage() {}, disconnect() {}, onMessage: { addListener() {}, removeListener() {} } }),
        sendMessage: () => {},
        onMessage: { addListener() {}, removeListener() {} },
    };
    window.chrome.app = { isInstalled: false, InstallState: {}, RunningState: {} };
    window.chrome.csi = () => ({});
    window.chrome.loadTimes = () => ({});

    if (headless) {
        const clean = ua.replace('HeadlessChrome', 'Chrome');
        define(Navigator.prototype, 'userAgent', () => clean);
        define(Navigator.prototype, 'appVersion', () => clean.replace('Mozilla/', ''));
        if (/Linux/.test(ua)) define(Navigator.prototype, 'platform', () => 'Win32');
        const v = '131';
        const brands = [
            { brand: 'Chromium', version: v },
            { brand: 'Google Chrome', version: v },
            { brand: 'Not_A Brand', version: '24' },
        ];
        define(Navigator.prototype, 'userAgentData', () => ({
            brands, mobile: false, platform: 'Windows',
            getHighEntropyValues: () => Promise.resolve({
                brands, mobile: false, platform: 'Windows', platformVersion: '15.0.0',
                architecture: 'x86', bitness: '64', model: '', wow64: false,
                uaFullVersion: v + '.0.0.0', fullVersionList: brands,
            }),
            toJSON: () => ({ brands, mobile: false, platform: 'Windows' }),
        }));
    }

    const query = Permissions.prototype.query;
    Permissions.prototype.query = new Proxy(query, {
        apply: (target, self, args) => {
            const d = args && args[0];
            if (d && d.name === 'notifications') {
                return Promise.resolve({ state: Notification.permission, onchange: null });
            }
            return Reflect.apply(target, self, args);
        },
    });

    const params = (proto) => {
        if (!proto) return;
        const orig = proto.getParameter;
        proto.getParameter = new Proxy(orig, {
            apply: (target, self, args) => {
                const p = args && args[0];
                if (p === 37445) return 'Intel Inc.';
                if (p === 37446) return 'ANGLE (Intel, Intel(R) UHD Graphics Direct3D11 vs_5_0 ps_5_0, D3D11)';
                return Reflect.apply(target, self, args);
            },
        });
    };
    params(window.WebGLRenderingContext && WebGLRenderingContext.prototype);
    params(window.WebGL2RenderingContext && WebGL2RenderingContext.prototype);
})();
"""

CHALLENGE = ("just a moment", "un momento", "checking your browser", "verificando")
TURNSTILE = 'iframe[src*="challenges.cloudflare.com"], .cf-turnstile, #challenge-stage'


def label(title):
    if not isinstance(title, str):
        return "otro"
    text = title.lower()
    if any(mark in text for mark in CHALLENGE):
        return "reto"
    if "could not be satisfied" in text or "azure" in text:
        return "azure"
    if "cloudflare" in text or "access denied" in text or "attention required" in text:
        return "cf"
    return "otro"


def _cause(exc):
    text = str(exc).lower() if exc else ""
    if "already in use" in text or "singleton" in text:
        return "perfil ocupado"
    if (
        "not found" in text
        or "distribution" in text
        or "executable" in text
        or "channel" in text
    ):
        return "canal ausente"
    return "desconocido"


async def wait_challenge(tab, budget=CHALLENGE_BUDGET):
    deadline = monotonic() + budget / 1000
    saw = False
    while monotonic() < deadline:
        context = getattr(tab, "context", None)
        if context is not None:
            with suppress(Exception):
                for cookie in await context.cookies("https://es.wallapop.com"):
                    if cookie.get("name") == "cf_clearance":
                        return True
        with suppress(Exception):
            hits = await tab.locator(TURNSTILE).count()
            if isinstance(hits, int) and hits:
                saw = True
                await asyncio.sleep(0.4)
                continue
        with suppress(Exception):
            title = (await tab.title() or "").lower()
            if title and any(mark in title for mark in CHALLENGE):
                saw = True
            elif saw and title:
                return True
            elif title and not saw:
                return False
        await asyncio.sleep(0.4)
    return False


@dataclass
class SearchCursor:
    """Requested offset, reset to the actual position if the page was lost."""

    offset: int


class Browser:
    def __init__(self, handler, *, runtime):
        self.runtime = runtime
        self.driver = self.context = self.tab = None
        self.rung = 0
        self.lock = asyncio.Lock()
        self.handler = handler
        self.search_tabs = {}

    async def aclose(self):
        async with self.lock:
            await self.close_resources()

    async def close_page(self):
        if self.tab is not None:
            with suppress(Exception):
                await self.tab.close()
            self.tab = None

    async def close_resources(self):
        await self.close_page()
        self.search_tabs.clear()
        context, self.context = self.context, None
        if context is not None:
            with suppress(Exception):
                await context.close()
        driver, self.driver = self.driver, None
        if driver is not None:
            with suppress(Exception):
                await driver.stop()

    def _rung(self):
        try:
            return min(
                int(self.runtime.LADDER_FILE.read_text().strip()), len(LADDER) - 1
            )
        except Exception:
            return 0

    def _save(self, rung):
        with suppress(Exception):
            self.runtime.LADDER_FILE.parent.mkdir(parents=True, exist_ok=True)
            self.runtime.LADDER_FILE.write_text(str(rung))

    async def open(self):
        from playwright.async_api import async_playwright

        self.driver = await async_playwright().start()
        rung = self._rung()
        last = None
        while rung < len(LADDER):
            channel, headless = LADDER[rung]
            options = dict(
                chromium_sandbox=not hasattr(os, "geteuid") or os.geteuid() != 0,
                ignore_default_args=["--enable-automation"],
                locale="es-ES",
                timezone_id="Europe/Madrid",
                viewport={"width": 1366, "height": 768},
                screen={"width": 1366, "height": 768},
                device_scale_factor=1,
                color_scheme="light",
                service_workers="allow",
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-first-run",
                    "--window-size=1366,768",
                ],
            )
            if channel:
                options["channel"] = channel
                options["headless"] = bool(headless)
                options["user_agent"] = CHROME_UA
            try:
                self.context = await self.driver.chromium.launch_persistent_context(
                    str(self.runtime.CONTEXT_DIR), **options
                )
            except Exception as exc:
                if _cause(exc) == "perfil ocupado":
                    with suppress(Exception):
                        await self.driver.stop()
                    raise Unavailable("perfil ocupado", 60) from exc
                last = exc
                rung += 1
                self._save(rung)
                continue
            self.rung = rung
            with suppress(Exception):
                await self.context.add_init_script(INIT)
            return
        with suppress(Exception):
            await self.driver.stop()
        raise Unavailable("navegador no disponible: " + _cause(last), 3600) from last

    async def ensure_page(self):
        if self.tab is not None:
            return
        if self.context is None:
            await self.open()
        pages = self.context.pages
        if pages and not self.search_tabs:
            self.tab = pages[0]
        else:
            self.tab = await self.context.new_page()
        await self.tab.route("**/*", self.handler or self.runtime.restrict)

    async def has_clearance(self):
        if self.context is None:
            return False
        now = time()
        with suppress(Exception):
            for cookie in await self.context.cookies("https://es.wallapop.com"):
                if cookie.get("name") != "cf_clearance":
                    continue
                expires = cookie.get("expires")
                if not expires or expires > now + 120:
                    return True
        return False

    async def warm(self, budget=30000):
        if self.tab is None:
            return "sin pestaña"
        if await self.has_clearance():
            return None
        try:
            document = await self.tab.goto(
                HOME, wait_until="domcontentloaded", timeout=budget
            )
        except Exception as exc:
            return "navegacion: " + type(exc).__name__
        status = getattr(document, "status", None)
        if status in (403, 503):
            if not await self.runtime.wait_challenge(self.tab):
                return f"HTTP {status} · {label(await self.tab.title())}"
            return None
        if isinstance(status, int) and status >= 400:
            return f"HTTP {status} · {label(await self.tab.title())}"
        return None

    async def select_search(self, url, cursor):
        # The site owns the continuation. Keep one tab per rotating query, never
        # serialize session data or replay all preceding pages on a cold start.
        previous = self.search_tabs.pop(url, None)
        if previous is not None:
            expected, self.tab = previous
            if cursor.offset == expected and not self.tab.is_closed():
                return True
            await self.close_page()
        elif len(self.search_tabs) >= 12:
            _, self.tab = self.search_tabs.pop(next(iter(self.search_tabs)))
            await self.close_page()
        cursor.offset = 0
        return False

    async def capture(self, url, *, cursor=None):
        try:
            from playwright.async_api import async_playwright  # noqa: F401
        except ImportError as exc:
            raise Unavailable("Playwright no instalado", 3600) from exc

        async with self.lock:
            started = self.runtime.monotonic()
            ready = None
            warm = None
            advance = cursor is not None and await self.select_search(url, cursor)
            cold = self.tab is None
            try:
                await self.ensure_page()
                if cold:
                    warm = await self.warm()
                ready = self.runtime.monotonic()
                data = await self.runtime.read_search(
                    self.tab, None if advance else url
                )
                if cursor is not None:
                    self.search_tabs[url] = cursor.offset + 40, self.tab
                    self.tab = None
                return data
            except Unavailable as exc:
                end = self.runtime.monotonic()
                launch = round(1000 * ((ready or end) - started)) if cold else 0
                timing = f"arranque {launch} ms" if cold else "navegador reutilizado"
                if ready is not None:
                    timing += f" · consulta {round(1000 * (end - ready))} ms"
                note = f" · calentamiento: {warm}" if warm else ""
                await self.close_page()
                if self.context is None:
                    await self.close_resources()
                raise Unavailable(f"{exc.reason}{note} · {timing}", exc.wait) from None
            except (Exception, asyncio.CancelledError):
                await self.close_page()
                if self.context is None:
                    await self.close_resources()
                raise


async def restrict(route):
    u = urlsplit(route.request.url)
    if (
        u.scheme == "https"
        and u.hostname
        in {
            "web-static.wallapop.com",
            "wallapop.com",
            "www.wallapop.com",
            "es.wallapop.com",
            "api.wallapop.com",
            "cdn.wallapop.com",
            "feature-flag.wallapop.com",
            "challenges.cloudflare.com",
            "static.cloudflareinsights.com",
        }
        and u.port in (None, 443)
        and route.request.method in ("GET", "OPTIONS", "POST")
        and route.request.resource_type not in {"image", "media"}
    ):
        await route.continue_()
    else:
        await route.abort()


def check(response, stage="documento", tag=""):
    suffix = f" · {tag}" if tag and tag != "otro" else ""
    detail = f"{stage} · HTTP {response.status}{suffix}"
    if response.status == 401:
        raise Unavailable(f"acceso denegado · {detail}", 900)
    if response.status == 403:
        raise Unavailable(f"acceso denegado · {detail}", 3600)
    if response.status == 429:
        import httpx

        from .ebay import Browse as Ebay

        try:
            Ebay.check(httpx.Response(429, headers=response.headers))
        except Unavailable as exc:
            raise Unavailable(f"cuota · {detail}", exc.wait) from None
    if response.status != 200:
        raise Unavailable(f"respuesta inesperada · {detail}", 300)


async def read_search(tab, url):
    from playwright.async_api import TimeoutError as Slow

    try:
        return await _search(tab, url)
    except (Slow, asyncio.TimeoutError) as exc:
        raise Unavailable("busqueda sin respuesta", 300) from exc


async def _search(tab, url):
    def matches(response):
        u = urlsplit(response.url)
        return (
            u.scheme == "https"
            and u.netloc == "api.wallapop.com"
            and u.path == "/api/v3/search/section"
            and response.request.method == "GET"
        )

    async with tab.expect_response(matches, timeout=20000) as event:
        if url is None:
            await _advance(tab)
        else:
            await _navigate(tab, url)
    response = await event.value
    check(
        response,
        "búsqueda",
        label(await tab.title()) if response.status in (403, 503) else "",
    )
    try:
        return await response.json()
    except ValueError:
        raise Unavailable("búsqueda · HTTP 200 · JSON inválido", 300) from None


async def _advance(tab):
    # The first continuation has a button. Some longer result lists load on scroll.
    button = tab.get_by_text("Cargar más", exact=False).first
    if await button.is_visible():
        await button.click(timeout=15000)
    else:
        await tab.keyboard.press("End")


async def _navigate(tab, url):
    document = await tab.goto(url, wait_until="commit", timeout=15000)
    if document is None:
        raise Unavailable("sin documento", 300)
    if document.status in (403, 503):
        if not await wait_challenge(tab):
            tag = label(await tab.title())
            if tag == "reto":
                raise Unavailable(f"reto no resuelto · HTTP {document.status}", 1800)
            check(document, "documento", tag)
    else:
        check(document)

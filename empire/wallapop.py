"""Experimental, opt-in, read-only browser source for authorized searches."""

import asyncio
import hashlib
import os
import re
from contextlib import suppress
from datetime import datetime
from decimal import DecimalException
from pathlib import Path
from time import monotonic
from urllib.parse import urlencode, urlsplit

from security import clean_text, listing_url, photo_url

from .domain import Listing, State
from .ebay import Unavailable, cents
from .finance import limits
from .market import scope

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
CHALLENGE = ("just a moment", "un momento", "checking your browser", "verificando")


def label(title):
    if not isinstance(title, str):
        return "otro"
    text = title.lower()
    if any(mark in text for mark in CHALLENGE):
        return "reto"
    if "cloudflare" in text or "access denied" in text or "attention required" in text:
        return "cf"
    return "otro"


def _cause(exc):
    text = str(exc).lower() if exc else ""
    if "already in use" in text or "singleton" in text:
        return "perfil ocupado"
    if "executable" in text or "channel" in text:
        return "canal ausente"
    return "desconocido"


async def wait_challenge(tab, budget=CHALLENGE_BUDGET):
    try:
        await tab.wait_for_function(
            "() => document.title && !/just a moment|un momento|checking your browser"
            "|verificando/i.test(document.title) && document.readyState === 'complete'",
            timeout=budget,
        )
        return True
    except Exception:
        return False


def window(job, cfg, cash):
    local = scope(cfg, job.category)
    bounds = limits(local, cash)
    # Discovery continues on a suspended budget. Eligibility stays with the backend.
    return local.minimum, local.maximum if bounds["suspended"] else bounds["maximum"]


def state(row):
    raw = row.get("state")
    if row.get("sold") is True or raw in ("sold", "vendido"):
        return State.SOLD
    if raw in ("withdrawn", "expired", "retirado"):
        return State.WITHDRAWN
    if row.get("reserved") is True or raw in ("reserved", "reservado"):
        return State.RESERVED
    if raw in ("available", "active", "disponible"):
        return State.AVAILABLE
    return State.UNKNOWN


def photos(images):
    result = []
    for image in images if isinstance(images, list) else []:
        if not isinstance(image, dict):
            continue
        urls = image.get("urls")
        urls = urls if isinstance(urls, dict) else {}
        for url in (urls.get("large"), urls.get("medium"), urls.get("small"), image.get("url")):
            if isinstance(url, str) and url.startswith("https://cdn.wallapop.com/"):
                with suppress(ValueError):
                    result.append(photo_url(url))
                    break
        if len(result) == 8:
            break
    return result


def timestamp(raw):
    if not isinstance(raw, str):
        raise ValueError("fecha")
    return datetime.fromisoformat(raw)


def listing(row, job):
    ident = row["id"]
    if type(ident) not in (str, int) or not str(ident).strip():
        raise ValueError("id")
    price = row["price"]
    amount = cents({"currency": price["currency"], "value": price["amount"]})
    slug = row["web_slug"]
    if not isinstance(slug, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,256}", slug):
        raise ValueError("enlace")
    created = timestamp(row["created_at"])
    category = row.get("category_name") or job.category or "Sin clasificar"
    category_id = row.get("category_id")
    city = row.get("location")
    city = city.get("city") if isinstance(city, dict) else None
    return Listing(
        platform="wallapop", external_id=f"wallapop_{ident}", feed="browse",
        origin="observado", state=state(row), price=amount, currency="EUR",
        price_confirmed=False, url=listing_url(f"https://es.wallapop.com/item/{slug}"),
        title=clean_text(row["title"], 150),
        description=clean_text(row.get("description") or "", 2000),
        category=clean_text(category, 80),
        category_ids=[str(category_id)] if category_id is not None else [],
        location=clean_text(city, 80) if isinstance(city, str) and city else None,
        photos=photos(row.get("images")), favorites=row.get("favorites"),
        created=created, updated=timestamp(row["modified_at"]) if row.get("modified_at") else created,
    )


class Browse:
    platform = "wallapop"
    sandbox = False

    def __init__(self, handler=None):
        self.driver = self.context = self.tab = None
        self.lock = asyncio.Lock()
        self.handler = handler

    def parameters(self, job, cfg, cash):
        low, high = window(job, cfg, cash)
        params = {"order_by": "newest", "min_sale_price": f"{low/100:.2f}",
                  "max_sale_price": f"{high/100:.2f}"}
        if job.term:
            params["keywords"] = job.term
        if job.category_id:
            params["category_ids"] = job.category_id
        return params

    def signature(self, job, cfg, cash):
        query = urlencode(self.parameters(job, cfg, cash))
        return hashlib.sha256(("wallapop:" + query).encode()).hexdigest()

    async def page(self, job, cfg, cash, offset):
        if offset < 0 or offset % 40 or offset >= cfg.browse_pages * 40:
            raise Unavailable("página inválida")
        params = self.parameters(job, cfg, cash)
        data = await self.capture("https://es.wallapop.com/app/search?" +
                                  urlencode(params | {"start": offset}))
        rows = data.get("search_objects") if isinstance(data, dict) else None
        if not isinstance(rows, list) or len(rows) > 500:
            raise Unavailable("formato de resultados desconocido", 300)
        if offset and data.get("start") != offset:
            raise Unavailable("avance de página sin confirmar", 300)
        low, high = window(job, cfg, cash)
        valid = rejected = 0
        items = {}
        for row in rows:
            try:
                item = listing(row, job)
            except (KeyError, TypeError, ValueError, DecimalException, OverflowError):
                rejected += 1
                continue
            valid += 1
            if low <= item.price <= high:
                old = items.get(item.external_id)
                if old is None or old.updated < item.updated:
                    items[item.external_id] = item
        if rows and not valid:
            raise Unavailable("ningún anuncio válido", 300)
        # Never guess an opaque cursor or assume the provider honored start.
        more = bool(data.get("next_page")) and len(rows) == 40 and data.get("start") == offset
        total = data.get("total_count")
        return list(items.values()), dict(
            offset=offset, step=40, ids=list(items), more=more, rejected=rejected,
            signature=self.signature(job, cfg, cash), partial=True,
            total=total if type(total) is int and 0 <= total < 2**63 else 0,
            limit=cfg.browse_pages * 40,
        )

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
            return min(int(LADDER_FILE.read_text().strip()), len(LADDER) - 1)
        except Exception:
            return 0

    def _save(self, rung):
        with suppress(Exception):
            LADDER_FILE.parent.mkdir(parents=True, exist_ok=True)
            LADDER_FILE.write_text(str(rung))

    async def open(self):
        from playwright.async_api import async_playwright

        self.driver = await async_playwright().start()
        rung = self._rung()
        last = None
        while rung < len(LADDER):
            channel, headless = LADDER[rung]
            options = dict(
                chromium_sandbox=True, locale="es-ES", timezone_id="Europe/Madrid",
                viewport={"width": 1366, "height": 768}, service_workers="allow",
                args=["--disable-blink-features=AutomationControlled", "--no-first-run"],
            )
            if channel:
                options["channel"] = channel
            if headless:
                options["headless"] = True
            if channel != "msedge":
                options["user_agent"] = EDGE_UA
            try:
                self.context = await self.driver.chromium.launch_persistent_context(
                    str(CONTEXT_DIR), **options)
                return
            except Exception as exc:
                last = exc
                rung += 1
                self._save(rung)
        raise Unavailable(f"navegador no disponible · {_cause(last)}", 3600) from last

    async def ensure_page(self):
        if self.tab is not None:
            return
        if self.context is None:
            await self.open()
        pages = self.context.pages
        self.tab = pages[0] if pages else await self.context.new_page()
        await self.tab.route("**/*", self.handler or restrict)

    async def has_clearance(self):
        try:
            return any(c.get("name") == "cf_clearance" for c in await self.context.cookies())
        except Exception:
            return False

    async def warm(self, budget=30000):
        if self.tab is None or await self.has_clearance():
            return True
        with suppress(Exception):
            await self.tab.goto(HOME, wait_until="domcontentloaded", timeout=budget)
            return await wait_challenge(self.tab, budget)
        return False

    async def capture(self, url):
        try:
            from playwright.async_api import async_playwright  # noqa: F401
        except ImportError as exc:
            raise Unavailable("Playwright no instalado", 3600) from exc

        async with self.lock:
            started = monotonic()
            ready = None
            cold = self.tab is None
            try:
                await self.ensure_page()
                if cold:
                    await self.warm()
                ready = monotonic()
                return await read_search(self.tab, url)
            except Unavailable as exc:
                end = monotonic()
                launch = round(1000 * ((ready or end) - started)) if cold else 0
                timing = f"arranque {launch} ms" if cold else "navegador reutilizado"
                if ready is not None:
                    timing += f" · consulta {round(1000 * (end - ready))} ms"
                await self.close_page()
                if self.context is None:
                    await self.close_resources()
                raise Unavailable(f"{exc.reason} · {timing}", exc.wait) from None
            except (Exception, asyncio.CancelledError):
                await self.close_page()
                if self.context is None:
                    await self.close_resources()
                raise


async def restrict(route):
    u = urlsplit(route.request.url)
    if (u.scheme == "https" and u.hostname in {
        "wallapop.com", "www.wallapop.com", "es.wallapop.com",
        "api.wallapop.com", "cdn.wallapop.com", "challenges.cloudflare.com",
    } and u.port in (None, 443) and route.request.method in ("GET", "OPTIONS", "POST")
            and route.request.resource_type not in {"image", "media", "font"}):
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
    def matches(response):
        u = urlsplit(response.url)
        return (u.scheme == "https" and u.netloc == "api.wallapop.com"
                and u.path == "/api/v3/search" and response.request.method == "GET")

    async with tab.expect_response(matches, timeout=20000) as event:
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
    response = await event.value
    check(response, "búsqueda", label(await tab.title()) if response.status in (403, 503) else "")
    try:
        return await response.json()
    except ValueError:
        raise Unavailable("búsqueda · HTTP 200 · JSON inválido", 300) from None
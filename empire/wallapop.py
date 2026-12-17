"""Experimental, opt-in, read-only browser source for authorized searches."""

import asyncio
import hashlib
import re
from time import monotonic
from contextlib import suppress
from datetime import datetime
from decimal import DecimalException
from urllib.parse import urlencode, urlsplit

from security import clean_text, listing_url, photo_url

from .domain import Listing, State
from .ebay import Unavailable, cents
from .finance import limits
from .market import scope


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

    def __init__(self):
        self.driver = self.browser = self.tab = None
        self.lock = asyncio.Lock()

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

    async def close_resources(self):
        browser, driver = self.browser, self.driver
        self.browser = self.driver = self.tab = None
        if browser:
            with suppress(Exception):
                await browser.close()
        if driver:
            with suppress(Exception):
                await driver.stop()

    async def capture(self, url):
        try:
            from playwright.async_api import async_playwright
        except ImportError as exc:
            raise Unavailable("Playwright no instalado", 3600) from exc

        async with self.lock:
            started = monotonic()
            ready = None
            cold = self.tab is None
            try:
                if self.tab is None:
                    self.driver = await async_playwright().start()
                    try:
                        self.browser = await self.driver.chromium.launch(chromium_sandbox=True)
                    except Exception as exc:
                        raise Unavailable("Chromium no disponible", 3600) from exc
                    self.tab = await self.browser.new_page(locale="es-ES", service_workers="block")
                    await self.tab.route("**/*", restrict)
                ready = monotonic()
                return await read_search(self.tab, url)
            except Unavailable as exc:
                end = monotonic()
                launch = round(1000 * ((ready or end) - started)) if cold else 0
                timing = f"arranque {launch} ms" if cold else "navegador reutilizado"
                if ready is not None:
                    timing += f" · consulta {round(1000 * (end - ready))} ms"
                await self.close_resources()
                raise Unavailable(f"{exc.reason} · {timing}", exc.wait) from None
            except (Exception, asyncio.CancelledError):
                await self.close_resources()
                raise


async def restrict(route):
    u = urlsplit(route.request.url)
    if (u.scheme == "https" and u.hostname in {
        "wallapop.com", "www.wallapop.com", "es.wallapop.com",
        "api.wallapop.com", "cdn.wallapop.com",
    } and u.port in (None, 443) and route.request.method in ("GET", "OPTIONS")
            and route.request.resource_type not in {"image", "media", "font"}):
        await route.continue_()
    else:
        await route.abort()


def check(response, stage="documento"):
    detail = f"{stage} · HTTP {response.status}"
    if response.status in (401, 403):
        raise Unavailable(f"acceso denegado · {detail}", 253402300799)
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

    async with tab.expect_response(matches, timeout=10000) as event:
        document = await tab.goto(url, wait_until="commit", timeout=10000)
        if document is None:
            raise Unavailable("sin documento", 300)
        check(document)
    response = await event.value
    check(response, "búsqueda")
    try:
        return await response.json()
    except ValueError:
        raise Unavailable("búsqueda · HTTP 200 · JSON inválido", 300) from None

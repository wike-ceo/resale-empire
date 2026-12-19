"""Experimental, opt-in, read-only browser source for authorized searches."""

import hashlib
import re
import sys
from contextlib import suppress
from datetime import UTC, datetime
from decimal import DecimalException
from time import monotonic as monotonic
from urllib.parse import urlencode

from security import clean_text, listing_url, photo_url

from .domain import Listing, State
from .ebay import Unavailable, cents
from .finance import limits
from .market import scope
from .stealth import CHALLENGE_BUDGET as CHALLENGE_BUDGET
from .stealth import CONTEXT_DIR as CONTEXT_DIR
from .stealth import LADDER_FILE as LADDER_FILE
from .stealth import (
    Browser,
    SearchCursor,
)
from .stealth import check as check
from .stealth import label as label
from .stealth import read_search as read_search
from .stealth import restrict as restrict
from .stealth import wait_challenge as wait_challenge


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
        for url in (
            urls.get("big"),
            urls.get("large"),
            urls.get("medium"),
            urls.get("small"),
        ):
            if isinstance(url, str):
                url = url.split("?")[0]
                with suppress(ValueError):
                    result.append(photo_url(url))
                    break
        if len(result) == 8:
            break
    return result


def timestamp(raw):
    if isinstance(raw, dict):
        raw = raw.get("seconds", raw.get("value"))
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        value = float(raw)
        if value > 1e11:
            value /= 1000
        return datetime.fromtimestamp(value, UTC)
    if not isinstance(raw, str):
        raise ValueError("fecha")
    return datetime.fromisoformat(raw)


def taxonomy(row, job):
    path = row.get("taxonomy")
    path = path if isinstance(path, list) else []
    names = [
        x["name"]
        for x in path
        if isinstance(x, dict) and isinstance(x.get("name"), str) and x["name"]
    ]
    ids = [
        str(x["id"])
        for x in path
        if isinstance(x, dict) and str(x.get("id", "")).isdigit()
    ]
    label = " · ".join(names[-2:]) if names else (job.category or "")
    return label[:80], ids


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
    category, category_ids = taxonomy(row, job)
    category = category or "Sin clasificar"
    city = row.get("location")
    city = city.get("city") if isinstance(city, dict) else None
    photos_list = photos(row.get("images"))
    return Listing(
        platform="wallapop",
        external_id=f"wallapop_{ident}",
        feed="browse",
        origin="observado",
        state=state(row),
        price=amount,
        currency="EUR",
        price_confirmed=False,
        url=listing_url(f"https://es.wallapop.com/item/{slug}"),
        title=clean_text(row["title"], 150),
        description=clean_text(row.get("description") or "", 2000),
        category=clean_text(category, 80),
        category_ids=category_ids[:32],
        location=clean_text(city, 80) if isinstance(city, str) and city else None,
        photos=photos_list,
        image_url=photos_list[0] if photos_list else None,
        favorites=row.get("favorites"),
        created=created,
        updated=timestamp(row["modified_at"]) if row.get("modified_at") else created,
    )


class Browse(Browser):
    platform = "wallapop"
    sandbox = False

    def __init__(self, handler=None):
        # Resolve the public hooks at call time, including after a monitor restart.
        super().__init__(handler, runtime=sys.modules[__name__])

    def parameters(self, job, cfg, cash):
        low, high = window(job, cfg, cash)
        params = {
            "order_by": "newest",
            "min_sale_price": f"{low / 100:.2f}",
            "max_sale_price": f"{high / 100:.2f}",
        }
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
        cursor = SearchCursor(offset)
        data = await self.capture(
            "https://es.wallapop.com/app/search?" + urlencode(params), cursor=cursor
        )
        body = data.get("data") if isinstance(data, dict) else None
        body = body.get("section") if isinstance(body, dict) else None
        rows = body.get("items") if isinstance(body, dict) else None
        if not isinstance(rows, list) or len(rows) > 500:
            raise Unavailable("formato de resultados desconocido", 300)
        low, high = window(job, cfg, cash)
        valid = rejected = 0
        seen = {}
        items = {}
        for row in rows:
            try:
                item = listing(row, job)
            except (
                KeyError,
                TypeError,
                ValueError,
                DecimalException,
                OverflowError,
            ) as exc:
                rejected += 1
                name = type(exc).__name__
                seen[name] = seen.get(name, 0) + 1
                continue
            valid += 1
            if low <= item.price <= high:
                old = items.get(item.external_id)
                if old is None or old.updated < item.updated:
                    items[item.external_id] = item
        if rows and not valid:
            raise Unavailable(
                "ningún anuncio válido · "
                + ",".join(f"{k}:{v}" for k, v in seen.items()),
                300,
            )
        meta = data.get("meta") if isinstance(data, dict) else None
        meta = meta if isinstance(meta, dict) else {}
        # Opaque next_page token; the provider no longer echoes start or total.
        more = bool(meta.get("next_page")) and len(rows) == 40
        return list(items.values()), {
            "offset": cursor.offset,
            "step": 40,
            "ids": list(items),
            "more": more,
            "rejected": rejected,
            "signature": self.signature(job, cfg, cash),
            "partial": True,
            "total": 0,
            "limit": cfg.browse_pages * 40,
        }

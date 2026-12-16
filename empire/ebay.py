"""Official Browse API, ES fixed-price results only. Never follow response URLs."""

import asyncio
import hashlib
import re
import time
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import httpx

from security import photo_url

from .domain import Listing, State
from .finance import limits
from .market import scope


class Unavailable(Exception):
    def __init__(self, reason="respuesta inválida", wait=60):
        self.reason = reason
        self.wait = wait
        super().__init__(reason)


def cents(price):
    if price["currency"] != "EUR":
        raise ValueError("Moneda incompatible")
    amount = Decimal(str(price["value"])) * 100
    if (
        not amount.is_finite()
        or not 0 <= amount <= 100_000_000
        or amount != int(amount)
    ):
        raise ValueError("Importe inválido")
    return int(amount)


def listing(row, sandbox):
    legacy = str(row.get("legacyItemId") or "")
    match = re.fullmatch(r"v1\|([0-9]{6,20})\|([0-9]{1,20})", row["itemId"])
    if not match or legacy and legacy != match[1]:
        raise ValueError("Identidad incompatible")
    key = match[1] + ("_" + match[2] if match[2] != "0" else "")
    if "FIXED_PRICE" not in row["buyingOptions"]:
        raise ValueError("No es precio fijo")
    now = datetime.now(UTC)
    created = datetime.fromisoformat(row["itemCreationDate"])
    if row.get("itemEndDate") and datetime.fromisoformat(row["itemEndDate"]) <= now:
        return None
    categories = row["categories"]
    leaf = set(row.get("leafCategoryIds", []))
    category = next(
        (c["categoryName"] for c in categories if c.get("categoryId") in leaf),
        categories[-1]["categoryName"],
    )

    def usable_photo(entry):
        url = entry.get("imageUrl") if isinstance(entry, dict) else None
        if isinstance(url, str) and url.startswith("https://i.ebayimg.com/"):
            try:
                return photo_url(url)
            except ValueError:
                pass
        return None

    image = usable_photo(row.get("image"))
    gallery = []
    extra = row.get("additionalImages")
    if isinstance(extra, list):
        for entry in extra[:8]:
            url = usable_photo(entry)
            if url and url != image and url not in gallery:
                gallery.append(url)
    shipping = [
        cents(x["shippingCost"])
        for x in row.get("shippingOptions", [])
        if x.get("shippingCost", {}).get("currency") == "EUR"
    ]
    url = None
    if not sandbox:
        parsed = urlsplit(row["itemWebUrl"])
        if (
            parsed.scheme != "https"
            or parsed.netloc
            not in {"www.ebay.es", "www.ebay.com", "ebay.es", "ebay.com"}
            or parsed.path.rstrip("/").split("/")[-1] != match[1]
        ):
            raise ValueError("Destino incompatible")
        url = f"https://{parsed.netloc}/itm/{match[1]}"
    username = (row.get("seller") or {}).get("username")
    return Listing(
        seller_ref=hashlib.sha256(username.encode()).hexdigest()
        if isinstance(username, str) and username
        else None,
        location=(row.get("itemLocation") or {}).get("city") or None,
        external_id=("sandbox_" if sandbox else "ebay_") + key,
        origin="sandbox" if sandbox else "observado",
        platform="ebay",
        feed="browse",
        created=created,
        updated=now,
        category=category,
        category_ids=[c["categoryId"] for c in categories if "categoryId" in c],
        title=row["title"],
        description=row.get("shortDescription", ""),
        condition=row.get("condition"),
        price=cents(row["price"]),
        currency="EUR",
        state=State.AVAILABLE,
        price_confirmed=not bool(
            row.get("itemGroupHref") or row.get("priceDisplayCondition")
        ),
        favorites=row.get("watchCount"),
        delivery=min(shipping) if shipping else None,
        url=url,
        image_url=image,
        photos=gallery,
    )


class Browse:
    def __init__(self, mode, client_id, secret, transport=None):
        if mode not in {"production", "sandbox"} or not client_id or not secret:
            raise ValueError("Falta configuración de eBay")
        self.sandbox = mode == "sandbox"
        self.host = (
            "https://api.sandbox.ebay.com" if self.sandbox else "https://api.ebay.com"
        )
        self.auth = httpx.BasicAuth(client_id, secret)
        self.client = httpx.AsyncClient(
            base_url=self.host,
            transport=transport,
            trust_env=False,
            timeout=10,
            follow_redirects=False,
        )
        self.token = None
        self.expiry = 0
        self.lock = asyncio.Lock()

    @staticmethod
    def check(response):
        if response.status_code == 429:
            wait = response.headers.get("Retry-After", "60")
            try:
                delay = (
                    int(wait)
                    if wait.isdecimal()
                    else int(parsedate_to_datetime(wait).timestamp() - time.time()) + 1
                )
            except (TypeError, ValueError, OverflowError):
                delay = 60
            # A malformed header must not overflow the persistent retry timestamp.
            raise Unavailable("cuota", min(253402300799, max(delay, 60)))
        if response.status_code in (401, 403):
            raise Unavailable("autorización", 300)
        if response.status_code != 200:
            raise Unavailable("servicio", 60)
        return response.json()

    async def access(self):
        if not self.token or time.monotonic() >= self.expiry:
            result = self.check(
                await self.client.post(
                    "/identity/v1/oauth2/token",
                    auth=self.auth,
                    data={
                        "grant_type": "client_credentials",
                        "scope": "https://api.ebay.com/oauth/api_scope",
                    },
                )
            )
            token = result["access_token"]
            if (
                not isinstance(token, str)
                or not token
                or len(token) > 8192
                or not token.isascii()
                or not token.isprintable()
                or " " in token
                or type(result.get("expires_in")) is not int
                or result["expires_in"] <= 0
            ):
                raise Unavailable("autorización")
            self.expiry = time.monotonic() + max(0, int(result["expires_in"]) - 60)
            self.token = token
        return self.token

    @staticmethod
    def parameters(search, cfg, cash):
        cfg = scope(cfg, search.category)
        window = limits(cfg, cash)
        low, high = cfg.minimum, window["maximum"]
        if window["suspended"] or high < low:
            # Keep general discovery running without implying purchasing power.
            low, high = cfg.minimum, cfg.maximum
        params = {
            "fieldgroups": "MATCHING_ITEMS,EXTENDED",
            "sort": "newlyListed",
            "limit": 50,
            "offset": 0,
            "filter": f"buyingOptions:{{FIXED_PRICE}},price:[{low / 100:.2f}..{high / 100:.2f}],priceCurrency:EUR",
        }
        if search.term:
            params["q"] = search.term
        if search.category_id:
            params["category_ids"] = search.category_id
        return params

    def signature(self, job, cfg, cash):
        return self.host + self.parameters(job, cfg, cash)["filter"]

    async def search(self, search, cfg, cash):
        rows, page = await self.page(search, cfg, cash, 0)
        return rows, page["partial"]

    async def page(self, search, cfg, cash, offset):
        params = self.parameters(search, cfg, cash)
        if offset < 0 or offset % 50 or offset >= cfg.browse_pages * 50:
            raise Unavailable("página inválida")
        params["offset"] = offset
        async with self.lock:
            try:
                token = await self.access()
                response = await self.client.get(
                    "/buy/browse/v1/item_summary/search",
                    params=params,
                    headers={
                        "Authorization": "Bearer " + token,
                        "X-EBAY-C-MARKETPLACE-ID": "EBAY_ES",
                        "Accept-Language": "es-ES",
                    },
                )
                if response.status_code == 401:
                    self.token = None
                data = self.check(response)
                total = data["total"]
                rows = data.get("itemSummaries", [])
                if (
                    type(total) is not int
                    or total < 0
                    or data.get("warnings")
                    or data.get("errors")
                    or type(data.get("offset", 0)) is not int
                    or data.get("offset", 0) != offset
                    or (
                        "limit" in data
                        and (type(data["limit"]) is not int or data["limit"] != 50)
                    )
                    or not isinstance(rows, list)
                    or len(rows) > 50
                    or (not rows and total > offset)
                ):
                    raise Unavailable("incompleta")
                items = [listing(r, self.sandbox) for r in rows]
                if len({item.external_id for item in items if item}) != sum(
                    i is not None for i in items
                ):
                    raise Unavailable("incompleta")
                # eBay documents total as approximate, not a pagination cursor.
                more = bool(
                    data.get("next") or (len(rows) == 50 and total > offset + len(rows))
                )
                valid = [i for i in items if i]
                return valid, {
                    "signature": self.signature(search, cfg, cash),
                    "total": total,
                    "offset": offset,
                    "more": more,
                    "short_page": more and len(rows) < 50,
                    "limit": cfg.browse_pages * 50,
                    "ids": [i.external_id for i in valid],
                    "partial": bool(
                        offset
                        or more
                        or total != len(rows)
                        or len(rows) == 50
                        or None in items
                    ),
                }
            except httpx.HTTPError:
                raise Unavailable("red") from None
            except (
                KeyError,
                ValueError,
                IndexError,
                TypeError,
                AttributeError,
                InvalidOperation,
                OverflowError,
            ):
                raise Unavailable() from None

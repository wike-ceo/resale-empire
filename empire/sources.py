"""Offline connectors for complete exports supplied by an authorized operator."""

import asyncio
import csv
import io
import json
from pathlib import Path

from .adapters import Fixtures
from .domain import Listing


def bounded(path: Path):
    with path.open("rb") as file:
        data = file.read(4_000_001)
    if len(data) > 4_000_000:
        raise ValueError("Archivo demasiado grande")
    return data.decode("utf-8-sig")


def identify(data, platform):
    if (
        data.get("origin", "observado") != "observado"
        or data.get("platform", platform) != platform
    ):
        raise ValueError("Origen incoherente")
    item = Listing.model_validate({**data, "platform": platform, "origin": "observado"})
    return Listing.model_validate(
        item.model_dump() | {"external_id": f"{platform}_{item.external_id}"}
    )


class WallapopExport:
    """Normalized JSON export. No scraping or network credentials."""

    def __init__(self, path: Path):
        self.path = path

    def read(self):
        rows = json.loads(bounded(self.path))
        if not isinstance(rows, list) or len(rows) > 1000:
            raise ValueError("Formato de instantánea inválido")
        return [identify(row, "wallapop") for row in rows]

    async def fetch(self):
        return await asyncio.to_thread(self.read)


class EbayExport:
    """CSV normalized to the Listing contract, in EUR cents."""

    def __init__(self, path: Path):
        self.path = path

    def read(self):
        rows = []
        reader = csv.DictReader(io.StringIO(bounded(self.path)))
        required = {
            "external_id",
            "title",
            "description",
            "category",
            "created",
            "updated",
            "price",
            "currency",
            "state",
        }
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Faltan cabeceras")
        for raw in reader:
            if len(rows) >= 1000 or None in raw or None in raw.values():
                raise ValueError("Datos truncados")
            row = {k: v for k, v in raw.items() if v or k in required}
            for field in ("price", "favorites", "sale_price"):
                if field in row:
                    row[field] = int(row[field])
            if "price_confirmed" in row:
                if row["price_confirmed"] not in ("true", "false"):
                    raise ValueError("Confirmación inválida")
                row["price_confirmed"] = row["price_confirmed"] == "true"
            rows.append(identify(row, "ebay"))
        return rows

    async def fetch(self):
        return await asyncio.to_thread(self.read)


class Combined:
    """All-or-nothing snapshots. A failed platform never looks like a disappearance."""

    def __init__(self, *sources):
        self.sources = sources

    async def fetch(self):
        batches = await asyncio.gather(*(s.fetch() for s in self.sources))
        return [item for batch in batches for item in batch]


def database_path(env):
    market = env.get("RESALE_WALLAPOP_JSON") or env.get("RESALE_EBAY_CSV")
    return Path(
        env.get("RESALE_DB", "data/market.sqlite3" if market else "data/empire.sqlite3")
    )


def configured(env, demo):
    sources = []
    for name, adapter in (
        ("RESALE_WALLAPOP_JSON", WallapopExport),
        ("RESALE_EBAY_CSV", EbayExport),
    ):
        if env.get(name):
            sources.append(adapter(Path(env[name])))
    if sources:
        return Combined(*sources)
    return Fixtures(Path(env.get("RESALE_FIXTURES", demo)))

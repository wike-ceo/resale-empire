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
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            return data.decode("cp1252")
        except UnicodeDecodeError:
            raise ValueError("Codificación no reconocida") from None


def identify(data, platform):
    if (
        data.get("origin", "observado") != "observado"
        or data.get("platform", platform) != platform
        or data.get("feed", "file") != "file"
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
            for field in ("price", "favorites", "sale_price", "delivery"):
                if field in row:
                    row[field] = int(row[field])
            for field in ("defects", "accessories", "category_ids"):
                if field in row:
                    row[field] = json.loads(row[field])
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


def wallapop_live(env):
    if env.get("RESALE_WALLAPOP_LIVE") != "1":
        return None
    if env.get("RESALE_EBAY_MODE", "off") != "off":
        raise ValueError("Selecciona una sola fuente de búsqueda en vivo")
    if env.get("RESALE_OBSERVE") != "1":
        raise ValueError("Wallapop experimental requiere observación")
    from .wallapop import Browse as WallapopBrowse

    return WallapopBrowse()


def database_path(env):
    if env.get("RESALE_EBAY_MODE") == "sandbox":
        return Path(env.get("RESALE_DB", "data/sandbox.sqlite3"))
    market = (
        env.get("RESALE_WALLAPOP_JSON")
        or env.get("RESALE_WALLAPOP_LIVE") == "1"
        or env.get("RESALE_EBAY_CSV")
        or env.get("RESALE_EBAY_MODE") == "production"
    )
    return Path(
        env.get("RESALE_DB", "data/market.sqlite3" if market else "data/empire.sqlite3")
    )


def configured(env, demo, store):
    from .ebay import Browse
    from .fleet import Fleet

    mode = env.get("RESALE_EBAY_MODE", "off")
    browse = wallapop_live(env)
    if mode == "sandbox" and (
        env.get("RESALE_WALLAPOP_JSON") or env.get("RESALE_EBAY_CSV")
    ):
        raise ValueError("El entorno de pruebas requiere fuentes separadas")
    if mode != "off":
        prefix = "RESALE_EBAY_" + mode.upper()
        browse = Browse(mode, env.get(prefix + "_ID"), env.get(prefix + "_SECRET"))
    sources = {}
    for name, adapter in (
        ("RESALE_WALLAPOP_JSON", WallapopExport),
        ("RESALE_EBAY_CSV", EbayExport),
    ):
        if env.get(name):
            sources["ebay" if adapter is EbayExport else "wallapop"] = adapter(
                Path(env[name])
            )
    if not sources and not browse and env.get("RESALE_OBSERVE") != "1":
        sources["demo"] = Fixtures(Path(env.get("RESALE_FIXTURES", demo)))
    return Fleet(store, sources, browse)


def preflight(env, store):
    """Validate a complete personal import before enabling the monitor. Never call eBay."""
    results = {}
    if wallapop_live(env):
        from importlib.util import find_spec

        if find_spec("playwright") is None:
            raise ValueError("Falta Playwright para Wallapop")

        results["wallapop_live"] = "solo configuración, sin conexión"
    seen = set()
    for name, key, adapter in (
        ("wallapop", "RESALE_WALLAPOP_JSON", WallapopExport),
        ("ebay", "RESALE_EBAY_CSV", EbayExport),
    ):
        if not env.get(key):
            continue
        path = Path(env[key])
        if not path.is_absolute():
            raise ValueError("Usa rutas absolutas")
        rows = adapter(path).read()
        for row in rows:
            if row.external_id in seen:
                raise ValueError("Identificador duplicado")
            seen.add(row.external_id)
        store.validate_export(rows)
        results[name] = {
            "filas": len(rows),
            "categorías": len({i.category for i in rows}),
            "activas": sum(i.state == "disponible" for i in rows),
            "ventas con precio": sum(
                i.state == "vendido confirmado" and i.sale_price is not None
                for i in rows
            ),
        }
    mode = env.get("RESALE_EBAY_MODE", "off")
    if mode != "off":
        if mode not in ("sandbox", "production") or not all(
            env.get(f"RESALE_EBAY_{mode.upper()}_{k}") for k in ("ID", "SECRET")
        ):
            raise ValueError("Credenciales incompletas")
        results["browse"] = mode + " · solo configuración, sin conexión"
    return results

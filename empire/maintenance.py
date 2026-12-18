"""Offline maintenance. Never overwrite the original database."""

import argparse
import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, TypeAdapter

from . import catalog, cohorts
from .domain import Evidence, Label, Model, Traits
from .market import normalize, signals
from .sources import bounded, database_path, identify
from .storage import Store


class HistoricSale(Traits):
    platform: Literal["wallapop", "ebay"]
    origin: Literal["observado"]
    currency: Literal["EUR"]
    category: Label
    brand: Label | None = None
    model: Label
    variant: Label | None = None
    sale: Evidence


SALES = TypeAdapter(Annotated[list[HistoricSale], Field(max_length=10000)])


def import_sales(store: Store, path: Path):
    rows = SALES.validate_json(bounded(path))
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        for row in rows:
            sale = row.sale
            if (
                not sale.verified
                or sale.sold_at is None
                or sale.sold_at > datetime.now(UTC)
                or not normalize(row.model)
                or not normalize(row.category)
            ):
                raise ValueError(
                    "Se requiere una venta confirmada, identificada y fechada"
                )
            catalog.record_sale(db, row, sale)
        return db.total_changes


class HistoricPrice(Model):
    platform: Literal["wallapop", "ebay"]
    observed: AwareDatetime
    listing: dict


PRICES = TypeAdapter(Annotated[list[HistoricPrice], Field(max_length=10000)])


def import_prices(store: Store, path: Path):
    """Attach prior observations to known listings without changing current offers."""
    rows = PRICES.validate_json(bounded(path))
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        current = store.items(db)
        now = datetime.now(UTC)
        cutoff = now - timedelta(days=store.settings(db).retention)
        for row in rows:
            item = identify(row.listing, row.platform)
            target = current.get(item.external_id)
            stamp = row.observed.astimezone(UTC).isoformat()
            if (
                not target
                or catalog.product(item) != catalog.product(target)
                or item.updated > row.observed
                or item.updated > target.updated
                or not cutoff <= row.observed <= now
            ):
                raise ValueError("Observación fuera del histórico del producto")
            status = signals(item, None)[0]
            args = (
                item.external_id,
                stamp,
                item.state,
                item.price,
                item.sale_price,
                item.favorites,
                status,
                item.origin,
            )
            old = db.execute(
                """SELECT id,observed,state,price,sale_price,favorites,price_status,origin
                          FROM observations WHERE id=? AND observed=?""",
                args[:2],
            ).fetchone()
            if old:
                if tuple(old) != args:
                    raise ValueError("Conflicto en el historial")
                continue
            db.execute(
                """INSERT INTO observations(id,observed,state,price,sale_price,favorites,price_status,origin,present)
                       VALUES(?,?,?,?,?,?,?,?,1)""",
                args,
            )
        return db.total_changes


def copy_database(source: Path, destination: Path, *, restore=False):
    """SQLite's backup API includes committed WAL data. Validate before publication."""
    with closing(
        sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)
    ) as src:
        src.execute("PRAGMA trusted_schema=OFF")
        if src.execute("PRAGMA user_version").fetchone()[0] not in (1, 2, 3):
            raise ValueError("Versión de esquema desconocida")
        destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        try:
            with closing(sqlite3.connect(destination)) as dst:
                src.backup(dst)
                dst.execute("PRAGMA trusted_schema=OFF")
                if (
                    dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
                    or dst.execute("PRAGMA foreign_key_check").fetchone()
                ):
                    raise ValueError("Base dañada")
                Store.settings(dst)
                Store.items(dst)
            if restore:
                store = Store(destination)
                with store.connection() as db:
                    db.execute("UPDATE account SET running=0")
                    db.execute(
                        "UPDATE outbox SET status='cancelled' WHERE status IN ('pending','suspended')"
                    )
                store.dashboard()
        except BaseException:
            destination.unlink(missing_ok=True)
            raise


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=(
            "backup",
            "restore",
            "import-followup",
            "import-sales",
            "import-prices",
        ),
    )
    parser.add_argument("path", type=Path)
    parser.add_argument("--db", type=Path, default=database_path(os.environ))
    args = parser.parse_args()
    if args.action == "import-followup":
        print(
            "Seguimientos nuevos",
            cohorts.import_followup(Store(args.db, initial_minimum=1000), args.path),
        )
    elif args.action == "import-sales":
        print(
            "Ventas nuevas:",
            import_sales(Store(args.db, initial_minimum=1000), args.path),
        )
    elif args.action == "import-prices":
        print(
            "Observaciones nuevas:",
            import_prices(Store(args.db, initial_minimum=1000), args.path),
        )
    elif args.action == "restore":
        copy_database(args.path, args.db, restore=True)
    else:
        copy_database(args.db, args.path)


if __name__ == "__main__":
    main()

"""Append-only follow-up with explicit as-of boundaries, independent of price history."""

import json
from collections import defaultdict
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, TypeAdapter

from . import catalog
from .domain import Model, State
from .market import normalize, product, signals
from .sources import bounded, identify
from .survival import Followup

# Additive extension, does not change the v3 ledger or the shape of its tables.
EXTENSION = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS analytics_schema(version INTEGER PRIMARY KEY CHECK(version=1));
INSERT OR IGNORE INTO analytics_schema VALUES(1);
CREATE TABLE IF NOT EXISTS followup(
 unit TEXT, known REAL, observed REAL NOT NULL, product TEXT NOT NULL, asking INTEGER NOT NULL,
 sold REAL, trace TEXT NOT NULL, PRIMARY KEY(unit,known));
CREATE INDEX IF NOT EXISTS followup_date ON followup(known);
CREATE TABLE IF NOT EXISTS daily_supply(product TEXT, day TEXT, active INTEGER,
 PRIMARY KEY(product,day));
CREATE INDEX IF NOT EXISTS supply_day ON daily_supply(day);
CREATE TABLE IF NOT EXISTS browse_progress(
 query TEXT PRIMARY KEY, term TEXT, signature TEXT, cursor INTEGER, total INTEGER, started REAL,
 seen TEXT, partial INTEGER, runs INTEGER, hits INTEGER, demand REAL, roi REAL, last_page INTEGER,
 updated REAL, capped INTEGER);
COMMIT;
"""


class Record(Model):
    platform: Literal["ebay", "wallapop"]
    known_at: AwareDatetime
    trace: Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")]
    listing: dict


RECORDS = TypeAdapter(Annotated[list[Record], Field(max_length=10000)])


def unit_key(item):
    return json.dumps(
        [item.origin, "shared", item.shared_ref]
        if item.shared_ref
        else [item.origin, item.platform, item.external_id]
    )


def age_days(db, item, identity, until):
    row = db.execute(
        """SELECT min(observed),max(observed),max(sold) FROM followup
      WHERE unit=? AND product=? AND known<=?""",
        (unit_key(item), json.dumps(identity), until),
    ).fetchone()
    if row[2] is None and row[0] is not None and row[1] > row[0]:
        return (row[1] - row[0]) / 86400
    return None


def append(db, item, identity, known, trace, *, strict=False):
    """Only direct observations advance follow-up. Never censor at the query clock."""
    observed = item.updated.timestamp()
    sold = item.sold_at.timestamp() if item.sold_at and item.sale_price else None
    if (
        observed > known
        or (strict and (signals(item, None)[2] or item.defects))
        or (
            sold is None
            and (
                item.state != State.AVAILABLE or signals(item, None)[0] != "confirmado"
            )
        )
    ):
        if strict:
            raise ValueError("Observación sin seguimiento válido")
        return False
    unit = unit_key(item)
    key = json.dumps(identity)
    row = (unit, known, observed, key, item.price, sold, trace)
    previous = db.execute(
        "SELECT * FROM followup WHERE unit=? ORDER BY known DESC LIMIT 1", (unit,)
    ).fetchone()
    if previous:
        if strict:
            same = db.execute(
                "SELECT * FROM followup WHERE unit=? AND known=?", (unit, known)
            ).fetchone()
            if same and tuple(same) == row:
                return False
        if (
            previous["sold"] is not None
            or previous["product"] != key
            or known <= previous["known"]
            or (sold if sold is not None else observed) < previous["observed"]
        ):
            if strict:
                raise ValueError("Información contradictoria o fuera de orden")
            return False
        if not strict and sold is None and observed - previous["observed"] < 3600:
            return False
    elif sold is not None:
        if strict:
            raise ValueError("Falta la oferta inicial")
        return False
    db.execute("INSERT INTO followup VALUES(?,?,?,?,?,?,?)", row)
    return True


def import_followup(store, path):
    records = RECORDS.validate_json(bounded(path))
    inserted = 0
    now = datetime.now(UTC)
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        for r in sorted(records, key=lambda r: r.known_at):
            item = identify(r.listing, r.platform)
            if (
                r.known_at > now
                or not normalize(item.model or "")
                or not normalize(item.category)
                or item.sales
            ):
                raise ValueError(
                    "Se requiere modelo, fecha conocida y anuncio sin comparables adjuntos"
                )
            inserted += append(
                db, item, product(item), r.known_at.timestamp(), r.trace, strict=True
            )
            catalog.record_sales(db, [item])
    return inserted


def cohorts(db, until, *, after=None):
    """No lookahead. Group only records actually available by the specified instant."""
    grouped = defaultdict(list)
    rows = db.execute(
        """WITH bounds AS (
            SELECT unit,min(known) AS first_known,max(known) AS last_known
            FROM followup WHERE known<=? GROUP BY unit
        )
        SELECT f.product,f.asking,f.observed AS start,coalesce(l.sold,l.observed) AS finish,l.sold
        FROM bounds b
        JOIN followup f ON f.unit=b.unit AND f.known=b.first_known
        JOIN followup l ON l.unit=b.unit AND l.known=b.last_known
        WHERE (? IS NULL OR (f.observed>? AND f.known>?))""",
        (until, after, after, after),
    )
    for row in rows:
        duration = row["finish"] - row["start"]
        if duration == 0 and row["sold"] is None:
            continue
        grouped[tuple(json.loads(row["product"]))].append(
            Followup(duration / 86400, row["sold"] is not None, row["asking"])
        )
    return grouped

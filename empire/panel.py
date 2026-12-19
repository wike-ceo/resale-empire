"""Private read models. Filters run on the full sample before pagination."""

import json
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from . import cohorts
from .domain import Model, Money, State, Weight
from .finance import Conflict, Key
from .market import normalize
from .survival import estimate

SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE panel_schema(version INTEGER PRIMARY KEY CHECK(version=1));
INSERT INTO panel_schema VALUES(1);
CREATE TABLE read_notices(id INTEGER PRIMARY KEY REFERENCES notice(id) ON DELETE CASCADE);
CREATE TABLE stock_steps(id INTEGER PRIMARY KEY,item TEXT NOT NULL REFERENCES inventory(item),
 stage TEXT NOT NULL, stamp TEXT NOT NULL, revision INTEGER NOT NULL);
CREATE INDEX stock_steps_item ON stock_steps(item,id);
CREATE INDEX price_drops ON observations(id,seq DESC) WHERE price_change<0;
COMMIT;
"""


def migrate(db):
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE name='panel_schema'"
    ).fetchone():
        db.executescript(SCHEMA)
    if [r[0] for r in db.execute("SELECT version FROM panel_schema")] != [1]:
        raise RuntimeError("Esquema de panel incompatible")


Stage = Literal[
    "en inventario",
    "en tránsito",
    "recibido",
    "en revisión",
    "publicado",
    "reservado",
    "en reparación",
    "preparado",
    "disponible",
    "vendido",
    "devuelto",
    "liquidado",
]
Index = Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)]


class Step(Model):
    item: Key
    stage: Stage
    revision: Index
    previous: Index


def change(db, cmd):
    db.execute("BEGIN IMMEDIATE")
    row = db.execute(
        "SELECT sold,(SELECT revision FROM account),coalesce((SELECT max(id) FROM stock_steps WHERE item=i.item),0) FROM inventory i WHERE i.item=?",
        (cmd.item,),
    ).fetchone()
    if not row or tuple(row[1:]) != (cmd.revision, cmd.previous):
        raise Conflict("Inventario desactualizado")
    if (
        bool(row[0]) != (cmd.stage in ("vendido", "liquidado"))
        or cmd.stage == "devuelto"
    ):
        raise Conflict("Utiliza el movimiento contable correspondiente")
    record_step(db, cmd.item, cmd.stage, cmd.revision)


def record_step(db, key, stage, revision):
    db.execute(
        "INSERT INTO stock_steps(item,stage,stamp,revision) VALUES(?,?,?,?)",
        (key, stage, datetime.now(UTC).isoformat(), revision),
    )


def add_steps(db, stock, items):
    for unit in stock:
        key = unit["item"]
        steps = [
            dict(r)
            for r in db.execute(
                "SELECT id,stage,stamp FROM stock_steps WHERE item=? ORDER BY id DESC LIMIT 20",
                (key,),
            )
        ]
        unit.update(
            steps=steps,
            step_id=steps[0]["id"] if steps else 0,
            stage=steps[0]["stage"]
            if steps
            else "vendido"
            if unit["sold"]
            else "en inventario",
            photo=items[key].image_url if key in items else None,
        )
        if not steps and not unit["sold"]:
            last = db.execute(
                "SELECT kind FROM journal WHERE item=? AND kind IN ('repair','return') ORDER BY seq DESC LIMIT 1",
                (key,),
            ).fetchone()
            if last:
                unit["stage"] = "devuelto" if last[0] == "return" else "en reparación"


class Receipt(Model):
    event: Index | None = None
    through: Index | None = None
    read: bool = Field(strict=True, default=True)

    @model_validator(mode="after")
    def valid(self):
        if bool(self.event) == bool(self.through) or (not self.read and not self.event):
            raise ValueError("Identificador de lectura incorrecto")
        return self


def mark_read(db, cmd):
    db.execute("BEGIN IMMEDIATE")
    if cmd.through:
        db.execute(
            "INSERT OR IGNORE INTO read_notices SELECT id FROM notice WHERE id<=?",
            (cmd.through,),
        )
    elif not db.execute("SELECT 1 FROM notice WHERE id=?", (cmd.event,)).fetchone():
        raise Conflict("Aviso no disponible")
    elif cmd.read:
        db.execute("INSERT OR IGNORE INTO read_notices VALUES(?)", (cmd.event,))
    else:
        db.execute("DELETE FROM read_notices WHERE id=?", (cmd.event,))


Short = Annotated[str, Field(max_length=100)]


class Filters(Model):
    ids: list[Key] = Field(default_factory=list, max_length=4)
    term: Short = ""
    category: Short = ""
    category_id: str = Field(default="", pattern=r"^[0-9]{0,12}$")
    location: Short = ""
    condition: Short = ""
    platform: Literal["", "demo", "wallapop", "ebay"] = ""
    origin: Literal["", "sintético", "sandbox", "observado"] = ""
    state: State | None = None
    confidence: Literal["", "alta", "baja", "simulada"] = ""
    risk: Literal["", "flagged", "clear"] = ""
    minimum: Money | None = None
    maximum: Money | None = None
    margin: int | None = Field(default=None, strict=True, ge=-100000000, le=100000000)
    roi: float | None = Field(default=None, ge=-100000, le=1000000, allow_inf_nan=False)
    probability: Weight | None = None
    days: Index | None = None
    sales: Index | None = None
    age: Index | None = None
    affordable: bool = Field(default=False, strict=True)
    favorite: bool = Field(default=False, strict=True)
    suspect: bool = Field(default=False, strict=True)
    unreviewed: bool = Field(default=False, strict=True)
    verified: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def validate_bounds(self):
        if (
            self.minimum is not None
            and self.maximum is not None
            and self.maximum < self.minimum
        ):
            raise ValueError("Rango incoherente")
        return self

    def includes(self, item, v, now, favorites):
        if self.ids:
            return item.external_id in self.ids
        if self.term and normalize(self.term) not in normalize(
            " ".join(
                [
                    item.title,
                    item.brand or "",
                    item.model or "",
                    item.variant or "",
                    item.category,
                ]
            )
        ):
            return False
        # A parent can be absent from the last two names kept for display.
        if self.category_id and item.category_ids:
            if self.category_id not in item.category_ids:
                return False
        elif self.category and normalize(self.category) not in normalize(item.category):
            return False
        for key in ("condition", "location"):
            if getattr(self, key) and normalize(getattr(self, key)) not in normalize(
                getattr(item, key) or ""
            ):
                return False
        if any(
            getattr(self, k) and getattr(self, k) != getattr(item, k)
            for k in ("platform", "origin", "state")
        ):
            return False
        return not any(
            (
                self.unreviewed and (v["decision"] is not None or v["owned"]),
                self.confidence and v["confidence"] != self.confidence,
                self.risk and (self.risk == "flagged") != bool(v["risk"]),
                self.favorite and item.external_id not in favorites,
                self.suspect and v["price_status"] == "confirmado",
                self.verified and v["classification"] != "verificable",
                self.affordable and not v["affordable"],
                self.minimum is not None and item.price < self.minimum,
                self.maximum is not None and item.price > self.maximum,
                self.age is not None
                and (now - item.created).total_seconds() > self.age * 3600,
                self.days is not None
                and (v["days_mean"] is None or v["days_mean"] > self.days),
                self.sales is not None and v["comparable_count"] < self.sales,
                self.probability is not None
                and (v.get("p30") is None or v["p30"] * 100 < self.probability),
                any(
                    getattr(self, k) is not None
                    and (v[k] is None or v[k] < getattr(self, k))
                    for k in ("margin", "roi")
                ),
            )
        )


def prepare(db, items, values, filters, order):
    now = datetime.now(UTC)
    saved = {r[0] for r in db.execute("SELECT item FROM favorites")}
    if order == "probability" or filters.probability is not None:
        samples = cohorts.cohorts(db, now.timestamp())
        points = {}
        for v in values.values():
            identity = v["identity"]
            if identity not in points:
                point = estimate(samples[identity])["horizons"]["30"]
                points[identity] = point["probability"] if point else None
            v["p30"] = points[identity]
    if order == "drop":
        for key, stamp in db.execute(
            "SELECT id,max(observed) FROM observations WHERE price_change<0 AND price_status='confirmado' GROUP BY id"
        ):
            if key in values:
                values[key]["last_drop"] = stamp
    return now, saved


def rank(row, order):
    v = row["value"]
    rank = {
        "new": row["item"].created.timestamp(),
        "score": v["score"],
        "margin": v["margin"],
        "roi": v["roi"],
        "liquidity": v["components"]["turnover"]
        if v["days_mean"] is not None
        else None,
        "risk": -len(v["risk"]),
        "confidence": {"alta": 2, "simulada": 1, "baja": 0}[v["confidence"]],
        "sales": v["comparable_count"],
        "probability": v.get("p30"),
        "days": -v["days_mean"] if v["days_mean"] is not None else None,
        "cost": -v["cost"],
        "drop": v.get("last_drop"),
        "daily": v["daily"],
    }[order]
    return (
        v["opportunity"] if order == "score" else True,
        rank is not None,
        rank,
        v["score"],
        row["item"].created.timestamp(),
    )


def overview(db, items, values, now):
    best = sorted(
        (k for k, v in values.items() if v["opportunity"]),
        key=lambda k: -values[k]["score"],
    )
    latest, unread = db.execute(
        "SELECT coalesce(max(n.id),0),count(*)-count(r.id) FROM notice n LEFT JOIN read_notices r ON r.id=n.id"
    ).fetchone()
    importances = [
        k
        for k in best
        if values[k]["score"] >= 80 and (now - items[k].created).total_seconds() <= 7200
    ]
    return {
        "origins": sorted({v.origin for v in items.values()}),
        "opportunities": len(best),
        "priority": len(importances),
        "risk": sum(bool(v["risk"]) for v in values.values()),
        "unread": unread,
        "latest": latest,
        "db_bytes": db.execute("PRAGMA page_count").fetchone()[0]
        * db.execute("PRAGMA page_size").fetchone()[0],
        "best": [
            {
                "id": k,
                "title": items[k].title,
                "category": items[k].category,
                "origin": items[k].origin,
                "platform": items[k].platform,
                "price": items[k].price,
                **{
                    f: values[k][f]
                    for f in ("margin", "roi", "score", "priority_reason")
                },
            }
            for k in best[:5]
        ],
    }


def favorites_detail(db, rows, items, values):
    for row in rows:
        key = row["item"]
        info = db.execute(
            """SELECT min(observed),max(observed),
            sum(CASE WHEN price_change<0 AND price_status='confirmado' THEN -price_change ELSE 0 END)
            FROM observations WHERE id=? AND present=1""",
            (key,),
        ).fetchone()
        row.update(
            last=info[1],
            drops=info[2],
            risk=values[key]["risk"] if key in values else [],
            active=key in items and items[key].state == State.AVAILABLE,
            alerts=db.execute(
                "SELECT count(*) FROM notice WHERE item=?", (key,)
            ).fetchone()[0],
        )


class StockPage(Model):
    term: Short = ""
    mode: Literal["all", "open", "sold"] = "all"
    page: int = Field(default=1, ge=1, le=1_000_000, strict=True)
    size: int = Field(default=24, ge=1, le=100, strict=True)


class Inbox(Model):
    kind: Short = ""
    text: Short = ""
    status: Short = ""
    item: Short = ""
    unread: bool = Field(default=False, strict=True)
    level: Literal["", "priority", "critical"] = ""
    before: Index = 2**63 - 1


def inbox(db, query, threshold):
    from .alerts import LABELS

    db.create_function("fold", 1, normalize, deterministic=True)
    minimum = (
        threshold
        if query.level == "critical"
        else 75
        if query.level == "priority"
        else 0
    )
    rows = db.execute(
        """SELECT n.*,q.status,q.attempts,q.accepted,q.receipt,q.due,r.id IS NOT NULL AS seen FROM notice n
        LEFT JOIN outbox q ON n.id=q.event LEFT JOIN read_notices r ON r.id=n.id
        WHERE n.id<? AND (?='' OR n.kind=?) AND (?='' OR coalesce(q.status,'local')=?)
        AND (?='' OR n.item=?) AND n.priority>=? AND (?=0 OR r.id IS NULL)
        AND (?='' OR instr(fold(json_extract(n.body,'$.product')||' '||json_extract(n.body,'$.reason')),?)>0)
        ORDER BY n.id DESC LIMIT 25""",
        (
            query.before,
            query.kind,
            query.kind,
            query.status,
            query.status,
            query.item,
            query.item,
            minimum,
            query.unread,
            query.text,
            normalize(query.text),
        ),
    ).fetchall()
    return {
        "more": len(rows) > 24,
        "items": [
            dict(r) | {"body": json.loads(r["body"]), "label": LABELS[r["kind"]]}
            for r in rows[:24]
        ],
    }

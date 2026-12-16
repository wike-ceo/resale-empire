"""Transactional event history for local clients and optional delivery."""

import json
from datetime import UTC, datetime
from typing import Annotated

from pydantic import Field

from . import calibration, cohorts, commercial
from .domain import Model, State
from .market import deductions
from .survival import conditional, estimate

SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE alert_schema(version INTEGER PRIMARY KEY CHECK(version=1));
INSERT INTO alert_schema VALUES(1);
CREATE TABLE favorites(item TEXT PRIMARY KEY REFERENCES listings(id),added REAL NOT NULL);
CREATE TABLE notice(id INTEGER PRIMARY KEY AUTOINCREMENT, item TEXT NOT NULL, kind TEXT NOT NULL,
    stamp REAL NOT NULL, priority INTEGER NOT NULL, body TEXT NOT NULL,
    opportunity INTEGER UNIQUE REFERENCES opportunities(seq));
CREATE INDEX notice_item ON notice(item,kind,stamp);
CREATE INDEX notice_time ON notice(stamp);
CREATE TABLE signal_state(kind TEXT, subject TEXT, value INTEGER NOT NULL, updated REAL NOT NULL,
    PRIMARY KEY(kind,subject));
CREATE TABLE transport_calls(id INTEGER PRIMARY KEY,stamp REAL NOT NULL,notice INTEGER);
CREATE INDEX transport_window ON transport_calls(stamp);
CREATE TABLE service(id INTEGER PRIMARY KEY CHECK(id=1),retry_after REAL NOT NULL DEFAULT 0,
    heartbeat REAL, last_success TEXT, cycle_ms INTEGER, failures INTEGER NOT NULL DEFAULT 0);
INSERT INTO service(id) VALUES(1);
ALTER TABLE outbox RENAME TO old_queue;
CREATE TABLE outbox(seq INTEGER PRIMARY KEY,status TEXT NOT NULL DEFAULT 'pending',
    attempts INTEGER NOT NULL DEFAULT 0,due REAL NOT NULL DEFAULT 0,
    event INTEGER UNIQUE NOT NULL REFERENCES notice(id), lease TEXT, expires REAL NOT NULL DEFAULT 0,
    receipt INTEGER, accepted REAL);
INSERT INTO notice(item,kind,stamp,priority,body,opportunity)
    SELECT id,'opportunity',unixepoch(observed),score,
    json_object('product',title,'origin',origin,'url',url,'price',price,'cost',cost,
    'estimate',estimate,'margin',margin,'reason','Oportunidad histórica'),seq
    FROM opportunities ORDER BY seq;
INSERT INTO outbox(seq,status,attempts,due,event)
    SELECT q.seq,q.status,q.attempts,q.due,n.id FROM old_queue q JOIN notice n ON n.opportunity=q.seq;
DROP TABLE old_queue;
CREATE INDEX due_notifications ON outbox(status,due);
COMMIT;
"""


def migrate(db):
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE name='alert_schema'"
    ).fetchone():
        db.executescript(SCHEMA)
    if [r[0] for r in db.execute("SELECT version FROM alert_schema")] != [1]:
        raise RuntimeError("Versión de notificaciones desconocida")


class Favorite(Model):
    item: Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")]
    enabled: bool = Field(strict=True)


LABELS = {
    "opportunity": "Oportunidad",
    "price": "Cambio de precio",
    "favorite": "Favorito",
    "market": "Cambio de mercado",
    "aging": "Capital inmovilizado",
    "depreciation": "Depreciación",
}


def enabled(cfg, kind):
    return {
        "opportunity": cfg.alert_new,
        "price": cfg.alert_price,
        "favorite": cfg.alert_favorite,
        "market": cfg.alert_market,
        "aging": cfg.alert_inventory,
        "depreciation": cfg.alert_inventory,
    }[kind]


def emit(db, cfg, remote, now, key, kind, priority, body, opportunity=None):
    if opportunity is None and (
        not enabled(cfg, kind)
        or db.execute(
            "SELECT 1 FROM notice WHERE item=? AND kind=? AND stamp>?",
            (key, kind, now - cfg.cooldown_minutes * 60),
        ).fetchone()
    ):
        return False
    event = db.execute(
        "INSERT INTO notice(item,kind,stamp,priority,body,opportunity) VALUES(?,?,?,?,?,?)",
        (
            key,
            kind,
            now,
            priority,
            json.dumps(body, ensure_ascii=False, allow_nan=False),
            opportunity,
        ),
    ).lastrowid
    if (
        remote
        and cfg.notifications
        and enabled(cfg, kind)
        and (cfg.telegram_inventory or kind not in ("aging", "depreciation"))
    ):
        if opportunity:
            # Superseded prices cannot be delivered after a later rebound.
            db.execute(
                """UPDATE outbox SET status='cancelled' WHERE status IN ('suspended','pending')
                AND event IN (SELECT id FROM notice WHERE item=? AND opportunity IS NOT NULL AND id<?)""",
                (key, event),
            )
        db.execute(
            "INSERT INTO outbox(seq,event) VALUES(?,?)", (opportunity or -event, event)
        )
    return True


def rank(item, v, now, favorite):
    age = max(0, (now - item.created.timestamp()) / 60)
    parts = {
        "urgency": 20 if age <= 30 else 10 if age <= 120 else 0,
        "roi": min(25, max(0, int((v["roi"] or 0) / 2))),
        "demand": min(20, v["comparable_count"] * 2),
        "confidence": {"alta": 25, "simulada": 10}.get(v["confidence"], 0),
        "favorite": 10 if favorite else 0,
    }
    return sum(parts.values()), parts


def describe(item, v, now, reason, prior=None):
    return {
        "product": item.title,
        "category": item.category,
        "platform": item.platform,
        "origin": item.origin,
        "photo": item.image_url,
        "url": item.url,
        "price": item.price,
        "previous_price": prior.price if prior else None,
        "price_status": v["price_status"],
        "cost": v["cost"],
        "estimate": v["estimate"],
        "margin": v["margin"],
        "roi": v["roi"],
        "demand": v["comparable_count"],
        "supply": v["supply"],
        "days": v["days_mean"],
        "risk": v["risk"] + v["missing"],
        "confidence": v["confidence"],
        "age_minutes": max(0, int((now - item.created.timestamp()) / 60)),
        "reason": reason,
        "state": item.state,
        "identity": v["identity"],
    }


def probability(db, item, v, now, samples):
    identity = v["identity"]
    age = cohorts.age_days(db, item, identity, now)
    curve = (
        conditional(samples[identity], age)
        if age is not None
        else estimate(samples[identity])
    )
    return {
        "age_days": age,
        "p7": curve["horizons"]["7"],
        "p30": curve["horizons"]["30"],
        "median": curve["median"],
    }


def capture(db, cfg, remote, stamp, received, previous, values, new, samples):
    now = datetime.fromisoformat(stamp).timestamp()
    favorites = {r[0] for r in db.execute("SELECT item FROM favorites")}
    markets = set()
    for key, item in received.items():
        v = values[key]
        old = previous.get(key)
        watching = key in favorites
        changed = old and old.price != item.price and item.state == State.AVAILABLE
        significant = (
            changed
            and abs(item.price - old.price) * 100 >= old.price * cfg.price_change_pct
        )
        if key in new or (
            watching
            and (
                (significant and cfg.alert_price)
                or old
                and old.state != item.state
                and cfg.alert_favorite
            )
        ):
            kind = (
                "price"
                if changed and (key in new or cfg.alert_price)
                else "opportunity"
                if key in new
                else "favorite"
            )
            if key in new:
                reason = "Coste dentro del saldo libre, margen y rotación respaldados por comparables. Muestra parcial."
            elif significant and cfg.alert_price:
                reason = "Precio del favorito actualizado. Revisar antes de comprar."
            else:
                reason = f"Favorito de {old.state} a {item.state}. La ausencia no acredita venta."
            body = describe(item, v, now, reason, old if changed else None)
            priority, body["weights"] = rank(item, v, now, watching)
            if (
                item.state == State.AVAILABLE
                and not v["duplicate"]
                and not v["risk"]
                and v["price_status"] == "confirmado"
            ):
                if samples is None:
                    samples = cohorts.cohorts(db, now)
                body.update(probability(db, item, v, now, samples))
            emit(db, cfg, remote, now, key, kind, priority, body, new.get(key))
        identity = v["identity"]
        if (
            identity in markets
            or not cfg.alert_market
            or item.state != State.AVAILABLE
            or v["duplicate"]
            or v["comparable_count"] < 3
            or not v["estimate"]
            or v["stability"] < 50
            or v["risk"]
        ):
            continue
        markets.add(identity)
        subject = json.dumps(identity)
        row = db.execute(
            "SELECT value FROM signal_state WHERE kind='market' AND subject=?",
            (subject,),
        ).fetchone()
        price = v["estimate"]
        if not row or abs(price - row[0]) * 100 >= cfg.market_change_pct * row[0]:
            if row:
                reason = f"Cuartil inferior de ventas comparables de {row[0] / 100:.2f} € a {price / 100:.2f} €. Muestra parcial."
                emit(
                    db,
                    cfg,
                    remote,
                    now,
                    subject,
                    "market",
                    55,
                    {
                        "product": " ".join(identity[1:]).strip(),
                        "origin": item.origin,
                        "estimate": price,
                        "previous_estimate": row[0],
                        "demand": v["comparable_count"],
                        "reason": reason,
                    },
                )
            db.execute(
                "INSERT OR REPLACE INTO signal_state VALUES('market',?,?,?)",
                (subject, price, now),
            )


def stock(db, cfg, remote, now, values=None):
    """Emit on threshold crossings, not on every scan. No projected ageing price."""
    if not cfg.alert_inventory:
        return 0
    count = 0
    clock = datetime.fromtimestamp(now, UTC)
    for r in calibration.linked(db, opened=True):
        key = r["item"]
        info = commercial.stock_plan(r, (values or {}).get(key), cfg, clock)
        baseline = r["initial_reference"]
        current = (values or {}).get(key)
        ref = info["reference"]
        for kind in ("aging", "depreciation"):
            if kind == "depreciation" and (
                not baseline or not ref or values[key]["risk"]
            ):
                continue
            triggered = (
                now - datetime.fromisoformat(r["bought"]).timestamp()
                >= cfg.locked_days * 86400
                if kind == "aging"
                else (baseline - ref) * 100 >= baseline * cfg.depreciation_pct
            )
            flag = db.execute(
                "SELECT value FROM signal_state WHERE kind=? AND subject=?", (kind, key)
            ).fetchone()
            if triggered == bool(flag and flag[0]):
                continue
            db.execute(
                "INSERT OR REPLACE INTO signal_state VALUES(?,?,?,?)",
                (kind, key, int(triggered), now),
            )
            if triggered:
                reason = (
                    f"{info['age']} días de inventario. Revisar la rotación y la caja."
                )
                if kind == "depreciation":
                    reason = f"Descenso frente al cuartil inferior original de {baseline / 100:.2f} €. {info['note']}"
                extra = {}
                if ref and current:
                    margin = ref - deductions(ref, cfg) - cfg.selling - r["cost"]
                    extra = {
                        "margin": margin,
                        "roi": round(100 * margin / r["cost"], 2),
                        "demand": current["comparable_count"],
                        "supply": current["supply"],
                        "days": current["days_mean"],
                        "confidence": current["confidence"],
                    }
                count += emit(
                    db,
                    cfg,
                    remote,
                    now,
                    key,
                    kind,
                    95 if kind == "depreciation" else 80,
                    {
                        **extra,
                        "url": r["original_url"],
                        "product": r["title"] or key,
                        "origin": r["origin"] or "manual",
                        "platform": r["platform"],
                        "price": r["amount"],
                        "cost": r["cost"],
                        "estimate": ref,
                        "inventory_days": info["age"],
                        "risk": [info["depreciation_risk"]],
                        "reason": reason,
                        "baseline": baseline,
                    },
                )
    return count


def history(db, *, after=0, before=None, size=30):
    """Ascending consumption cursor or descending history. IDs never reused."""
    sql = """SELECT n.*,q.status,q.attempts,q.accepted,q.receipt,q.due,r.id IS NOT NULL AS seen FROM notice n LEFT JOIN outbox q ON q.event=n.id LEFT JOIN read_notices r ON r.id=n.id """
    if before is None:
        rows = db.execute(
            sql + "WHERE n.id>? ORDER BY n.id LIMIT ?", (after, size + 1)
        ).fetchall()
    else:
        rows = db.execute(
            sql + "WHERE n.id<? ORDER BY n.id DESC LIMIT ?", (before, size + 1)
        ).fetchall()
    items = [
        dict(r) | {"body": json.loads(r["body"]), "label": LABELS[r["kind"]]}
        for r in rows[:size]
    ]
    return {
        "version": 1,
        "items": items,
        "more": len(rows) > size,
        "cursor": items[-1]["id"] if items else after,
    }

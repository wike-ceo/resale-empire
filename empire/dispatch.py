"""One durable delivery path. Network calls never hold SQLite locks."""

import json
import secrets
import time
from datetime import UTC, datetime

from security import clean_text

from . import alerts, catalog, cohorts
from .domain import State


def quiet(cfg, now):
    start, end = cfg.quiet_from, cfg.quiet_until
    hour = datetime.fromtimestamp(now, UTC).hour
    return (hour - start) % 24 < (end - start) % 24


def message(kind, priority, b):
    lines = [f"{alerts.LABELS[kind]} · {b['origin']} · Prioridad {priority}/100"]
    if b.get("platform"):
        lines.append(b["platform"])
    for key, label in (
        ("previous_price", "Anterior"),
        ("price", "Precio"),
        ("cost", "Capital necesario"),
        ("estimate", "Reventa estimada"),
        ("margin", "Beneficio neto estimado"),
    ):
        if b.get(key) is not None:
            lines.append(f"{label} {b[key] / 100:.2f} €")
    for key, label, unit in (
        ("roi", "ROI", " %"),
        ("demand", "Demanda", " ventas comparables"),
        ("supply", "Oferta", " anuncios"),
        ("age_minutes", "Antigüedad", " min"),
        ("days", "Plazo medio", " días"),
        ("confidence", "Confianza", ""),
        ("price_status", "Precio", ""),
    ):
        if b.get(key) is not None:
            lines.append(f"{label} {b[key]}{unit}")
    for day in ("7", "30"):
        point = b.get("p" + day)
        if point:
            reference = (
                "desde seguimiento" if b.get("age_days") is None else "condicional"
            )
            lines.append(
                f"Venta a {day} d {reference} {point['probability']:.1%} (IC 95 % {point['low']:.1%}–{point['high']:.1%})"
            )
    if "risk" in b:
        lines.append(
            "Riesgos · "
            + clean_text(", ".join(b["risk"]) or "sin señales detectadas", 240)
        )
    lines.append(b["reason"])
    lines.extend(b[k] for k in ("url", "photo") if b.get(k))
    return clean_text(b["product"], 120).replace("\n", " "), clean_text(
        "\n".join(lines), 3000
    )


def preflight(store, db, cfg, row, now):
    kind, key = row["kind"], row["item"]
    body = json.loads(row["body"])
    if not alerts.enabled(cfg, kind):
        return None, "cancelled"
    if kind in ("aging", "depreciation"):
        if not cfg.telegram_inventory:
            return None, "cancelled"
        entry = db.execute(
            "SELECT cost,bought FROM inventory WHERE item=? AND sold IS NULL", (key,)
        ).fetchone()
        if not entry:
            return None, "cancelled"
        if (
            kind == "aging"
            and now - datetime.fromisoformat(entry["bought"]).timestamp()
            < 86400 * cfg.locked_days
        ):
            return None, "cancelled"
        if (
            kind == "depreciation"
            and (body["baseline"] - body["estimate"]) * 100
            < body["baseline"] * cfg.depreciation_pct
        ):
            return None, "cancelled"
        if entry["cost"] != body["cost"]:
            body["cost"] = entry["cost"]
            body.pop("margin", None)
            body.pop("roi", None)
        if not db.execute(
            "SELECT 1 FROM signal_state WHERE kind=? AND subject=? AND value=1",
            (kind, key),
        ).fetchone():
            return None, "cancelled"
    elif kind == "market":
        if (
            abs(body["estimate"] - body["previous_estimate"]) * 100
            < body["previous_estimate"] * cfg.market_change_pct
        ):
            return None, "cancelled"
        if not db.execute(
            "SELECT 1 FROM signal_state WHERE kind='market' AND subject=? AND value=?",
            (key, body["estimate"]),
        ).fetchone():
            return None, "cancelled"
    else:
        items = store.live_items(db)
        item = items.get(key)
        if (
            not item
            or item.price != body["price"]
            or item.state != body.get("state", State.AVAILABLE)
        ):
            return None, "cancelled"
        v = catalog.analyze(db, items, cfg)[key]
        if "identity" in body and tuple(body["identity"]) != v["identity"]:
            return None, "cancelled"
        if row["opportunity"] is not None:
            if v["owned"] or item.state != State.AVAILABLE:
                return None, "cancelled"
            if not v["affordable"]:
                return None, "suspended"
            if not v["opportunity"]:
                return None, "cancelled"
        elif not db.execute("SELECT 1 FROM favorites WHERE item=?", (key,)).fetchone():
            return None, "cancelled"
        body.update(
            alerts.describe(item, v, now, body["reason"])
            | {"previous_price": body.get("previous_price")}
        )
        if (
            item.state == State.AVAILABLE
            and not v["risk"]
            and v["price_status"] == "confirmado"
        ):
            samples = cohorts.cohorts(db, now)
            body.update(alerts.probability(db, item, v, now, samples))
        else:
            body.pop("p7", None)
            body.pop("p30", None)
    return message(kind, row["priority"], body), "pending"


def pending(store, claim=False):
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE" if claim else "BEGIN")
        now = time.time()
        cfg = store.settings(db)
        if (
            not cfg.notifications
            or db.execute("SELECT retry_after FROM service").fetchone()[0] > now
        ):
            return []
        if (
            db.execute(
                "SELECT count(*) FROM transport_calls WHERE stamp>?", (now - 3600,)
            ).fetchone()[0]
            >= cfg.hourly_limit
        ):
            return []
        threshold = (
            (cfg.critical_score if cfg.bypass_critical else 101)
            if quiet(cfg, now)
            else 0
        )
        row = db.execute(
            """SELECT n.*,q.seq,q.attempts FROM outbox q JOIN notice n ON q.event=n.id
            WHERE q.status='pending' AND q.due<=? AND q.expires<=? AND n.priority>=?
            ORDER BY n.priority DESC,q.due,n.id LIMIT 1""",
            (now, now, threshold),
        ).fetchone()
        if not row:
            return []
        if row["attempts"] >= 5:
            text, status = None, "failed"
        else:
            text, status = preflight(store, db, cfg, row, now)
        record = (row["seq"], row["attempts"], text, status)
        if not claim:
            return [record]
        lease = secrets.token_hex(16)
        db.execute(
            "UPDATE outbox SET lease=?,expires=?,attempts=attempts+? WHERE seq=?",
            (lease, now + 60, int(bool(text)), row["seq"]),
        )
        if text:
            db.execute(
                "INSERT INTO transport_calls(stamp,notice) VALUES(?,?)",
                (now, row["id"]),
            )
        return [(*record, lease)]


def finish(store, seq, attempts, status, lease=None, *, receipt=None, retry_after=0):
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        now = time.time()
        delay = (
            max(retry_after, min(3600, 5 * 2 ** min(10, attempts)))
            if status == "pending"
            else 0
        )
        if not db.execute(
            "SELECT 1 FROM outbox WHERE seq=? AND status='pending' AND lease IS ?",
            (seq, lease),
        ).fetchone():
            return
        if retry_after or status == "sent":
            db.execute(
                "UPDATE service SET retry_after=max(retry_after,?)",
                (now + max(1, retry_after),),
            )
        db.execute(
            """UPDATE outbox SET status=?,attempts=?,due=?,receipt=?,accepted=?,lease=NULL,expires=0
            WHERE seq=? AND status='pending' AND lease IS ?""",
            (
                status,
                attempts,
                now + delay if delay else 0,
                receipt if type(receipt) is int else None,
                now if status == "sent" else None,
                seq,
                lease,
            ),
        )

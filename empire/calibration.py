"""Small, auditable residual models. Only linked personal sales qualify."""

import hashlib
import json
from collections import defaultdict
from datetime import UTC, datetime
from statistics import mean
from typing import Annotated, Literal

from pydantic import Field

from .domain import Model
from .finance import Conflict, Note

MIN_TRAIN = 12
MIN_TEST = 5
SHRINK = 12
LIMIT = 0.50


class ModelChange(Model):
    kind: Literal["evaluate", "activate", "restore"]
    revision: Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]
    version: Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]
    experimental: bool = Field(default=False, strict=True)
    reason: Note


def axes(p):
    _, cat, brand, model, variant = p["identity"]
    price = p["price"]
    band = next(
        (x for x in (2500, 5000, 10000, 25000, 50000, 100000) if price < x), "superior"
    )
    levels = [
        ["global"],
        ["category", cat],
        ["platform", cat, p["platform"]],
        ["band", cat, band],
        ["strategy", cat, p["strategy"]],
    ]
    if brand:
        levels.append(["brand", cat, brand])
    if model:
        levels.append(["product", cat, brand, model])
    if variant:
        levels.append(["variant", cat, brand, model, variant])
    if p.get("condition"):
        levels.append(["condition", cat, p["condition"]])
    return [json.dumps(i) for i in levels]


def fit(rows):
    groups = defaultdict(lambda: [0, 0.0])
    for r in rows:
        residual = (r["profit"] - r["base"]) / r["cost"]
        for level in axes(r):
            groups[level][0] += 1
            groups[level][1] += max(-LIMIT, min(LIMIT, residual))
    return dict(groups)


def predict(model, p):
    """Shrink the category to the population, then pool local refinements."""
    levels = axes(p)
    adjustment = 0.0
    local = []
    for i, level in enumerate(levels):
        n, residual = model.get(level, (0, 0.0))
        if not n:
            continue
        value = (residual + SHRINK * adjustment) / (n + SHRINK)
        if i < 2:
            adjustment = value
        else:
            local.append(value)
    return p["base"] + round(p["cost"] * (mean(local) if local else adjustment))


def compare(rows, champion, active_since):
    ordered = sorted(rows, key=lambda x: (x["detected"], x["item"]))
    recent = [r for r in ordered if r["detected"] > active_since]
    test = recent[-max(MIN_TEST, len(recent) // 4) :]
    if len(test) < MIN_TEST:
        return None
    cutoff = test[0]["detected"]
    train = [r for r in ordered if r["detected"] < cutoff and r["sold"] < cutoff]
    if len(train) < MIN_TRAIN:
        return None
    candidate = fit(train)

    def errors(model):
        return [abs(predict(model, r) - r["profit"]) for r in test]

    a, b = errors(champion), errors(candidate)
    valid = mean(a) > 0 and mean(b) <= 0.95 * mean(a) and mean(b[-3:]) <= mean(a[-3:])
    digest = hashlib.sha256(
        json.dumps([train, test], sort_keys=True).encode()
    ).hexdigest()
    stats = {
        "train": len(train),
        "test": len(test),
        "cutoff": cutoff,
        "active_mae": round(mean(a), 2),
        "candidate_mae": round(mean(b), 2),
        "qualified": valid,
        "digest": digest,
        "train_ids": [r["item"] for r in train],
        "test_ids": [r["item"] for r in test],
        "recent_worse": sum(b[-3:]) > sum(a[-3:]),
        "reason": "Mejora mínima del 5 % sin empeorar los tres casos más recientes"
        if valid
        else "Mejora insuficiente o error reciente superior",
    }
    return candidate, stats


def linked(db, *, closed=False, opened=False):
    """Inventory costs are actual payments. Prediction fields are never recomputed."""
    sql = """SELECT i.*,c.origin,c.strategy,c.amount,c.frame,c.prediction,o.estimate AS initial_reference,o.url AS original_url,COALESCE(NULLIF(m.title,''),c.title) AS title,c.identity,c.platform,
        m.category AS declared_category,m.platform AS declared_platform,m.condition,m.notes,
        m.target_price,m.estimated_market_value,m.depreciation_bps_day,m.strategy AS declared_strategy
        FROM inventory i LEFT JOIN purchases c USING(item) LEFT JOIN inventory_meta m USING(item) LEFT JOIN opportunities o ON o.seq=c.prediction"""
    if opened:
        sql += " WHERE i.sold IS NULL"
    elif closed:
        sql += " WHERE i.sold IS NOT NULL AND c.origin='observado' AND c.prediction IS NOT NULL"
    for row in db.execute(sql):
        r = dict(row)
        if r["identity"]:
            r["identity"] = json.loads(r["identity"])
        if r["frame"]:
            r["frame"] = json.loads(r["frame"])
        if r["sold"]:
            r["profit"] = r["proceeds"] - r["cost"]
        yield r


def training(db):
    result = []
    for r in linked(db, closed=True):
        p = r["frame"]
        result.append(p | {"profit": r["profit"], "item": r["item"], "sold": r["sold"]})
    return result


def current(db):
    return db.execute(
        "SELECT * FROM model_changes ORDER BY seq DESC LIMIT 1"
    ).fetchone()


def invalidate(db, item):
    """Conservative barrier: a refunded linked sale can affect any fitted model."""
    if not db.execute(
        "SELECT 1 FROM purchases WHERE item=? AND prediction IS NOT NULL AND origin='observado'",
        (item,),
    ).fetchone():
        return
    db.execute(
        "INSERT INTO model_changes(stamp,version,kind,reason) VALUES(?,1,'refund','Venta vinculada devuelta. Reevaluación necesaria')",
        (datetime.now(UTC).isoformat(),),
    )


def barrier(db):
    return db.execute(
        "SELECT coalesce(max(stamp),'') FROM model_changes WHERE kind='refund'"
    ).fetchone()[0]


def pair(db):
    active = current(db)["version"]
    models = []
    for row in db.execute(
        "SELECT version,body FROM models WHERE version IN (?,(SELECT max(version) FROM models WHERE stamp>?)) ORDER BY version=? DESC",
        (active, barrier(db), active),
    ):
        models.append((row[0], json.loads(row[1])))
    return models


def propose(db):
    state = current(db)
    active = state["version"]
    evaluated = compare(training(db), pair(db)[0][1], state["stamp"])
    if evaluated is None:
        return None
    candidate, stats = evaluated
    if barrier(db):
        stats["digest"] = hashlib.sha256(
            (stats["digest"] + barrier(db)).encode()
        ).hexdigest()
    existing = db.execute(
        "SELECT version FROM models WHERE digest=? AND parent=?",
        (stats["digest"], active),
    ).fetchone()
    if existing:
        return existing[0]
    return db.execute(
        """INSERT INTO models(stamp,parent,body,report,digest)
          VALUES(?,?,?,?,?)""",
        (
            datetime.now(UTC).isoformat(),
            active,
            json.dumps(candidate),
            json.dumps(stats),
            stats["digest"],
        ),
    ).lastrowid


def change(db, cmd):
    db.execute("BEGIN IMMEDIATE")
    active = current(db)
    if cmd.revision != active["seq"]:
        raise Conflict("El modelo ha cambiado")
    if cmd.kind == "evaluate":
        if cmd.version != active["version"]:
            raise Conflict("Modelo obsoleto")
        return {"candidate": propose(db)}
    obj = db.execute(
        "SELECT parent,report,stamp FROM models WHERE version=?", (cmd.version,)
    ).fetchone()
    if (
        not obj
        or active["version"] == cmd.version
        or (cmd.version != 1 and obj["stamp"] <= barrier(db))
    ):
        raise Conflict("Versión no disponible")
    seen = db.execute(
        "SELECT 1 FROM model_changes WHERE version=?", (cmd.version,)
    ).fetchone()
    if cmd.kind == "restore" and not seen:
        raise Conflict("No existe activación anterior")
    qualified = json.loads(obj["report"])["qualified"]
    if cmd.kind == "activate" and obj["parent"] != active["version"]:
        raise Conflict("Reevalúa contra la versión activa")
    if not qualified and not cmd.experimental:
        raise Conflict("Requiere activación experimental explícita")
    db.execute(
        "INSERT INTO model_changes(stamp,version,kind,reason) VALUES(?,?,?,?)",
        (datetime.now(UTC).isoformat(), cmd.version, cmd.kind, cmd.reason),
    )
    return {"version": cmd.version}


def report(db):
    state = current(db)
    since = barrier(db)
    versions = [
        dict(r)
        | {
            "report": json.loads(r["report"]),
            "invalid": r["version"] != 1 and r["stamp"] <= since,
        }
        for r in db.execute(
            """SELECT version,parent,stamp,report,EXISTS(SELECT 1 FROM model_changes c WHERE c.version=m.version) used
        FROM models m WHERE version IN (SELECT version FROM models ORDER BY version DESC LIMIT 20)
        OR version IN (?,1) ORDER BY version DESC""",
            (state["version"],),
        )
    ]
    for row in versions:
        for field in ("train_ids", "test_ids"):
            row["report"].pop(field, None)
    return {
        "active": state["version"],
        "revision": state["seq"],
        "versions": versions,
        "changes": [
            dict(r)
            for r in db.execute(
                "SELECT * FROM model_changes ORDER BY seq DESC LIMIT 30"
            )
        ],
    }

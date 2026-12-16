"""Immutable reviews, link to actual cash movements and inventory policy."""

import json
from collections import Counter, defaultdict
from datetime import UTC, datetime
from statistics import mean, median
from typing import Annotated, Literal

from pydantic import Field

from . import calibration
from .discovery import crosspost
from .domain import Model
from .finance import Conflict, Key, Note
from .market import deductions, normalize, product, scope

STRATEGIES = ("rápida", "equilibrada", "margen")
SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE commercial_schema(version INTEGER PRIMARY KEY CHECK(version=1));
INSERT INTO commercial_schema VALUES(1);
CREATE TABLE models(version INTEGER PRIMARY KEY,stamp TEXT NOT NULL,parent INTEGER REFERENCES models(version),
 body TEXT NOT NULL,report TEXT NOT NULL,digest TEXT NOT NULL,UNIQUE(parent,digest));
INSERT INTO models VALUES(1,'',NULL,'{}','{"qualified":true,"reason":"Base comercial sin corrección personal"}','base');
CREATE TABLE model_changes(seq INTEGER PRIMARY KEY,stamp TEXT NOT NULL,version INTEGER NOT NULL REFERENCES models(version),kind TEXT NOT NULL,reason TEXT NOT NULL);
INSERT INTO model_changes VALUES(1,'',1,'base','Modelo inicial');
CREATE TABLE predictions(seq INTEGER PRIMARY KEY REFERENCES opportunities(seq),item TEXT NOT NULL,
 stamp TEXT NOT NULL,origin TEXT NOT NULL,category TEXT NOT NULL,body TEXT NOT NULL);
CREATE INDEX prediction_link ON predictions(item,seq DESC);
CREATE INDEX prediction_time ON predictions(stamp,origin,category);
CREATE TABLE reviews(seq INTEGER PRIMARY KEY,request TEXT NOT NULL UNIQUE,prediction INTEGER NOT NULL REFERENCES predictions(seq),
 stamp TEXT NOT NULL,kind TEXT NOT NULL,reason TEXT NOT NULL);
CREATE INDEX decision_link ON reviews(prediction,seq);
CREATE TABLE purchases(item TEXT PRIMARY KEY REFERENCES inventory(item),prediction INTEGER UNIQUE REFERENCES predictions(seq),
 origin TEXT NOT NULL,amount INTEGER NOT NULL,strategy TEXT NOT NULL,identity TEXT,platform TEXT,title TEXT,frame TEXT,fingerprint TEXT UNIQUE);
CREATE TABLE marks(item TEXT REFERENCES inventory(item),day TEXT,estimate INTEGER NOT NULL,PRIMARY KEY(item,day));
CREATE INDEX journal_item ON journal(item,seq);
"""
# Only hard-coded identifiers enter this migration.
IMMUTABLE = (
    "opportunities",
    "predictions",
    "reviews",
    "purchases",
    "models",
    "model_changes",
    "journal",
    "model_audit",
)
for table in IMMUTABLE:
    for verb in ("UPDATE", "DELETE"):
        SCHEMA += f"""CREATE TRIGGER freeze_{table}_{verb} BEFORE {verb} ON {table}
            BEGIN SELECT RAISE(ABORT,'Registro inmutable'); END;
        """
SCHEMA += "COMMIT;"


def prepare_names(db):
    """Astra v1 used decisions for the append-only review log. Neon used it for imports."""
    columns = {r[1] for r in db.execute("PRAGMA table_info(decisions)")}
    if "prediction" in columns and "request" in columns:
        db.executescript("""
        BEGIN IMMEDIATE;
        ALTER TABLE decisions RENAME TO reviews;
        DROP TRIGGER freeze_decisions_UPDATE;
        DROP TRIGGER freeze_decisions_DELETE;
        CREATE TRIGGER freeze_reviews_UPDATE BEFORE UPDATE ON reviews BEGIN SELECT RAISE(ABORT,'Registro inmutable'); END;
        CREATE TRIGGER freeze_reviews_DELETE BEFORE DELETE ON reviews BEGIN SELECT RAISE(ABORT,'Registro inmutable'); END;
        COMMIT;""")
    elif columns and "decision_id" not in columns:
        raise RuntimeError("Esquema de decisiones desconocido")


def migrate(db):
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE name='commercial_schema'"
    ).fetchone():
        db.executescript(SCHEMA)
    elif [r[0] for r in db.execute("SELECT version FROM commercial_schema")] != [1]:
        raise RuntimeError("Esquema comercial incompatible")
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE name='integration_schema'"
    ).fetchone():
        # Both originals and the interrupted integration can already have a subset.
        db.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE integration_schema(version INTEGER PRIMARY KEY CHECK(version=1));
        INSERT INTO integration_schema VALUES (1);
        CREATE TRIGGER IF NOT EXISTS freeze_model_audit_UPDATE BEFORE UPDATE ON model_audit BEGIN SELECT RAISE(ABORT,'Registro inmutable'); END;
        CREATE TRIGGER IF NOT EXISTS freeze_model_audit_DELETE BEFORE DELETE ON model_audit BEGIN SELECT RAISE(ABORT,'Registro inmutable'); END;
        CREATE TRIGGER IF NOT EXISTS immutable_import BEFORE UPDATE OF decision_id,item_id,data_scope,product,brand,variant,category,platform,condition,price_band,strategy,predicted_buy_price,predicted_costs,predicted_resale,predicted_days,predicted_prob_30,predicted_margin,predicted_score,model_version,evidence_json,created_at ON decisions BEGIN SELECT RAISE(ABORT,'Predicción inmutable'); END;
        CREATE TRIGGER IF NOT EXISTS retain_import BEFORE DELETE ON decisions BEGIN SELECT RAISE(ABORT,'Predicción inmutable'); END;
        CREATE TRIGGER IF NOT EXISTS immutable_model BEFORE UPDATE OF version,created_at,parent_version,params_json,metrics_json,explanation ON model_versions BEGIN SELECT RAISE(ABORT,'Modelo inmutable'); END;
        CREATE TRIGGER retain_closed BEFORE UPDATE ON outcomes WHEN OLD.status!='open' BEGIN SELECT RAISE(ABORT,'Resultado cerrado'); END;
        CREATE TRIGGER retain_outcome BEFORE DELETE ON outcomes BEGIN SELECT RAISE(ABORT,'Resultado cerrado'); END;
        UPDATE model_versions SET status='archived' WHERE version!='v0-baseline' AND status='active';
        UPDATE model_versions SET status='active' WHERE version='v0-baseline';
        CREATE UNIQUE INDEX one_import_champion ON model_versions(status) WHERE status='active';
        CREATE INDEX import_subject ON decisions(data_scope,item_id,action);
        CREATE INDEX scope_outcomes ON outcomes(data_scope,status,closed_at);
        CREATE INDEX open_stock ON inventory(sold,item);
        COMMIT;""")
    if [r[0] for r in db.execute("SELECT version FROM integration_schema")] != [1]:
        raise RuntimeError("Versión de integración desconocida")
    triggers = {
        r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='trigger'")
    }
    if not {
        "immutable_import",
        "retain_import",
        "immutable_model",
        "retain_closed",
        "retain_outcome",
    } <= triggers or any(
        f"freeze_{table}_{verb}" not in triggers
        for table in IMMUTABLE
        for verb in ("UPDATE", "DELETE")
    ):
        raise RuntimeError("Faltan protecciones del historial")


class Decision(Model):
    request: Key
    prediction: Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)]
    kind: Literal["accept", "discard", "reopen"]
    reason: Note
    previous: Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)] = 0


def decide(db, cmd):
    db.execute("BEGIN IMMEDIATE")
    old = db.execute(
        "SELECT prediction,kind,reason FROM reviews WHERE request=?", (cmd.request,)
    ).fetchone()
    if old:
        if tuple(old) != (cmd.prediction, cmd.kind, cmd.reason):
            raise Conflict("Referencia reutilizada")
        return
    row = db.execute(
        """SELECT p.item,d.seq,d.kind FROM predictions p LEFT JOIN reviews d ON d.prediction=p.seq
        WHERE p.seq=? ORDER BY d.seq DESC LIMIT 1""",
        (cmd.prediction,),
    ).fetchone()
    if (
        not row
        or (row["seq"] or 0) != cmd.previous
        or (row["kind"] == "discard" and cmd.kind != "reopen")
        or row["kind"] == cmd.kind
        or (cmd.kind == "reopen" and row["kind"] != "discard")
    ):
        raise Conflict("Decisión obsoleta")
    if db.execute("SELECT 1 FROM inventory WHERE item=?", (row["item"],)).fetchone():
        raise Conflict("Unidad ya comprada")
    db.execute(
        "INSERT INTO reviews(request,prediction,stamp,kind,reason) VALUES(?,?,?,?,?)",
        (
            cmd.request,
            cmd.prediction,
            datetime.now(UTC).isoformat(),
            cmd.kind,
            cmd.reason,
        ),
    )
    if cmd.kind == "discard":
        db.execute(
            "UPDATE outbox SET status='cancelled' WHERE seq=? AND status IN ('suspended','pending')",
            (cmd.prediction,),
        )


def frame(item, v, strategy="rápida"):
    return {
        "identity": list(v["identity"]),
        "price": item.price,
        "cost": v["cost"],
        "platform": item.platform,
        "condition": normalize(item.condition or ""),
        "strategy": strategy,
        "base": v["margin"],
        "estimate": v["estimate"],
        "days": v["days_mean"],
    }


def corrected(models, item, v):
    if item.origin != "observado" or v["margin"] is None:
        return v["margin"]
    return calibration.predict(models[0][1], frame(item, v))


def freeze(db, seq, item, v, cfg, now, models, curve):
    plans = {}
    for strategy, target in zip(STRATEGIES, v["targets"], strict=True):
        p = frame(item, v, strategy)
        p.update(
            detected=now,
            estimate=target,
            base=target - deductions(target, cfg) - p["cost"],
        )
        p["parallel"] = (
            {str(version): calibration.predict(model, p) for version, model in models}
            if item.origin == "observado"
            else {"1": p["base"]}
        )
        p["version"] = models[0][0] if item.origin == "observado" else 1
        p["expected"] = p["parallel"][str(p["version"])]
        plans[strategy] = p
    body = {
        "plans": plans,
        "source": list(product(item)),
        "fingerprint": crosspost(item),
        "exposure": v["exposure"],
        "forecast": curve,
        "sales": v["comparable_count"],
        "supply": v["supply"],
        "stability": v["stability"],
        "score": v["score"],
        "weights": cfg.weights.model_dump(),
        "thresholds": {
            k: getattr(scope(cfg, item.category), k)
            for k in (
                "min_roi_bps",
                "min_score",
                "min_profit",
                "product_limit",
                "category_limit",
                "budget",
            )
        },
        "components": v["components"],
        "hints": v["hints"],
        "confidence": v["confidence"],
        "fees": {
            k: getattr(cfg, k)
            for k in (
                "shipping",
                "protection",
                "repair",
                "selling",
                "other",
                "commission_bps",
                "depreciation_bps",
            )
        },
        "delivery": item.delivery,
        "available": db.execute("SELECT available FROM account").fetchone()[0],
        "reserve": cfg.reserve,
    }
    db.execute(
        "INSERT INTO predictions VALUES(?,?,?,?,?,?)",
        (seq, item.external_id, now, item.origin, v["identity"][1], json.dumps(body)),
    )


def buy(db, action):
    item = action.item
    row = db.execute("SELECT body FROM listings WHERE id=?", (item,)).fetchone()
    listing = json.loads(row[0]) if row else {}
    p = db.execute(
        "SELECT seq,body FROM predictions WHERE item=? ORDER BY seq DESC LIMIT 1",
        (item,),
    ).fetchone()
    if action.prediction is not None and (not p or action.prediction != p[0]):
        raise Conflict("Predicción incorrecta")
    original = json.loads(p[1]) if p else None
    plan = original["plans"][action.strategy] if action.prediction and row else None
    if action.prediction and not plan:
        raise Conflict("Anuncio ausente")
    if row:
        from .domain import Listing

        current = Listing.model_validate(listing)
        identity = product(current)
        fingerprint = crosspost(current)
        if fingerprint:
            if db.execute(
                "SELECT 1 FROM purchases WHERE fingerprint=?", (fingerprint,)
            ).fetchone():
                raise Conflict("Unidad compartida ya registrada")
            for (body,) in db.execute(
                "SELECT body FROM listings JOIN inventory ON item=id WHERE item<>?",
                (item,),
            ):
                if crosspost(Listing.model_validate_json(body)) == fingerprint:
                    raise Conflict("Unidad compartida ya registrada")
        if plan and (
            list(identity) != original["source"]
            or fingerprint != original["fingerprint"]
            or current.platform != plan["platform"]
            or current.price != plan["price"]
            or db.execute(
                "SELECT (SELECT kind FROM reviews WHERE prediction=? ORDER BY seq DESC LIMIT 1)",
                (p[0],),
            ).fetchone()[0]
            == "discard"
        ):
            raise Conflict("Predicción descartada o producto cambiado")
    else:
        identity = None
        fingerprint = None
    db.execute(
        """INSERT INTO purchases(item,prediction,origin,amount,strategy,identity,platform,title,frame,fingerprint)
        VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (
            item,
            p[0] if plan else None,
            listing.get("origin", "manual"),
            action.amount,
            action.strategy,
            json.dumps(plan["identity"] if plan else identity) if identity else None,
            listing.get("platform", "manual"),
            listing.get("title", item),
            json.dumps(plan) if plan else None,
            fingerprint,
        ),
    )


def exposure(db):
    by_product = Counter()
    by_category = Counter()
    for (
        identity,
        cost,
    ) in db.execute("""SELECT identity,cost FROM purchases JOIN inventory USING(item)
            WHERE sold IS NULL AND identity IS NOT NULL"""):
        key = tuple(json.loads(identity))
        by_product[key] += cost
        by_category[key[:2]] += cost
    return by_product, by_category


def annotate(db, items, values, cfg, cash):

    fingerprints = {
        r[0]
        for r in db.execute(
            "SELECT fingerprint FROM purchases WHERE fingerprint IS NOT NULL"
        )
    }
    models = calibration.pair(db)
    products, categories = exposure(db)
    latest = {
        r[0]: r[1:]
        for r in db.execute("""SELECT p.item,p.seq,d.kind,o.price,coalesce(d.seq,0) FROM predictions p JOIN opportunities o USING(seq)
        LEFT JOIN reviews d ON d.seq=(SELECT max(seq) FROM reviews WHERE prediction=p.seq)
        WHERE p.seq IN (SELECT max(seq) FROM predictions GROUP BY item)""")
    }
    for k, v in values.items():
        item = items[k]
        identity = v["identity"]
        paid = products[identity]
        category = categories[identity[:2]]
        rule = scope(cfg, item.category)
        ref, choice, price, previous = latest.get(k, (None, None, None, 0))
        v["previous_review"] = previous
        v["prediction"] = ref if price == item.price else None
        v["decision"] = choice if price == item.price else None
        v["personal_margin"] = corrected(models, item, v)
        v["model"] = models[0][0] if item.origin == "observado" else 1
        v["exposure"] = {
            "product": paid,
            "category": category,
            "cash_fraction": round(v["cost"] / cash, 4) if cash else None,
        }
        reasons = []
        if crosspost(item) in fingerprints:
            v["owned"] = True
            reasons.append("Unidad ya comprada")
        if rule.product_limit is not None and paid + v["cost"] > rule.product_limit:
            reasons.append("Límite de exposición del producto")
        if (
            rule.category_limit is not None
            and category + v["cost"] > rule.category_limit
        ):
            reasons.append("Límite de exposición de la categoría")
        if v["decision"] == "discard":
            reasons.append("Descartada por el operador")
        margin = v["personal_margin"]
        if (
            margin is not None
            and margin < v["margin"]
            and (
                margin <= 0
                or margin < rule.min_profit
                or margin * 10000 < rule.min_roi_bps * v["cost"]
            )
        ):
            reasons.append("Margen personal por debajo del umbral")
        if reasons:
            v["opportunity"] = False
        v["invalidation"] = reasons
        v["priority_reason"] = (
            f"Puntuación {v['score']}/100 con pesos configurados. {v['comparable_count']} comparables, {v['supply']} ofertas. Revisar si cambian estado, costes o disponibilidad."
        )
        v["classification"] = (
            "revisión manual"
            if reasons
            or v["risk"]
            or v["duplicate"]
            or v["price_status"] != "confirmado"
            else (
                "verificable"
                if v["opportunity"] and item.origin == "observado"
                else "especulativa"
                if v["missing"] or item.origin != "observado"
                else "fuera de criterios"
            )
        )
    return models


def attach(db, a):
    r = db.execute("SELECT body FROM predictions WHERE seq=?", (a["seq"],)).fetchone()
    a["original"] = json.loads(r[0]) if r else None
    if a["original"]:
        a["original"].pop("fingerprint", None)
    a["decisions"] = [
        dict(r)
        for r in db.execute(
            "SELECT seq,kind,reason,stamp FROM reviews WHERE prediction=? ORDER BY seq DESC LIMIT 10",
            (a["seq"],),
        )
    ]
    a["purchased"] = (
        db.execute("SELECT 1 FROM inventory WHERE item=?", (a["id"],)).fetchone()
        is not None
    )


def stock_plan(r, v, cfg, now):
    age = max(
        0,
        (
            (datetime.fromisoformat(r["sold"]) if r["sold"] else now)
            - datetime.fromisoformat(r["bought"])
        ).total_seconds()
        / 86400,
    )
    p = r["frame"]
    target = r.get("target_price") or (p["estimate"] if p else None)
    if v and r["identity"] != list(v["identity"]):
        v = None
    reference = (
        v["estimate"]
        if v and v["comparable_count"] >= 3 and v["stability"] >= 50
        else None
    )
    days = p["days"] if p else None
    variable = cfg.commission_bps + cfg.depreciation_bps
    paid = r["cost"]
    # Selling fee is prospective. Historical costs are never increased by estimates.
    cost = paid + cfg.selling
    break_even = (
        (cost * 10000 + 9999 - variable) // (10000 - variable)
        if variable < 10000
        else None
    )
    potential = target - cost - deductions(target, cfg) if target else None
    policy = scope(
        cfg, r["identity"][1] if r["identity"] else r.get("declared_category") or ""
    )
    minimum = policy.min_profit
    roi = policy.min_roi_bps
    suggestion = None
    if r["sold"]:
        note = "Venta registrada"
    elif age >= max(60, 3 * (days or 20)):
        note = "Evaluar liquidación con revisión de pérdidas y caja inmovilizada"
    elif not reference or not target or not break_even or v["risk"]:
        note = "Revisar descripción, estado y evidencia antes de fijar precio"
    elif potential is not None and (
        potential < minimum or potential * 10000 < roi * cost
    ):
        note = "Cambiar de estrategia. El objetivo incumple los mínimos actuales"
    elif age >= (days or 30) and reference < target:
        net = reference - cost - deductions(reference, cfg)
        if net >= minimum and net * 10000 >= roi * cost:
            suggestion = reference
            note = "Reducir al cuartil inferior verificado conservando el margen mínimo"
        else:
            note = "Cambiar de estrategia. La rebaja incumpliría los mínimos"
    elif age >= 2 * (days or 30):
        note = "Revisar descripción y estado. Se duplicó el plazo previsto"
    else:
        note = "Mantener el objetivo mientras lo respalden las ventas"
    return {
        "depreciation_risk": "alto"
        if age >= 45 or (r.get("depreciation_bps_day") or 0) >= 30
        else "medio"
        if age >= 21
        else "bajo",
        "declared": r.get("estimated_market_value"),
        "age": round(age, 2),
        "break_even": break_even,
        "reference": reference,
        "target": target,
        "potential": potential if not r["sold"] else None,
        "depreciation": round(100 * (reference / target - 1), 2)
        if target and reference
        else None,
        "note": note,
        "suggestion": suggestion,
        "strategy": r.get("declared_strategy") or r["strategy"],
        "acquisition": r["amount"],
        "forecast": p,
        "errors": errors(r, age) if p else None,
    }


def errors(r, age):
    p = r["frame"]
    return {
        "purchase": r["amount"] - p["price"],
        "cost": r["cost"] - p["cost"],
        "sale": r["proceeds"] - p["estimate"] if r["sold"] else None,
        "days": round(age - p["days"], 2)
        if r["sold"] and p["days"] is not None
        else None,
        "profit": r["profit"] - p["expected"] if r["sold"] else None,
    }


def performance(db, stock, values, cfg):
    now = datetime.now(UTC)
    visible = {s["item"]: s for s in stock}
    groups = defaultdict(list)
    closed = []
    total = Counter()
    shadow = defaultdict(list)
    attention = []
    portfolio = Counter()
    for r in calibration.linked(db):
        unit = r["item"]
        info = stock_plan(r, values.get(unit), cfg, now)
        if unit in visible:
            visible[unit].update(
                info,
                category=r["identity"][1] if r["identity"] else r["declared_category"],
                platform=r["platform"] or r["declared_platform"],
            )
            if r["origin"]:
                visible[unit].update(title=r["title"], origin=r["origin"])
            visible[unit]["marks"] = [
                dict(x)
                for x in db.execute(
                    "SELECT day,estimate FROM marks WHERE item=? ORDER BY day DESC LIMIT 30",
                    (unit,),
                )
            ][::-1]
            visible[unit]["events"] = [
                dict(x)
                for x in db.execute(
                    """SELECT kind,amount,stamp,json_extract(payload,'$.action.note') note FROM journal WHERE item=? ORDER BY seq DESC LIMIT 20""",
                    (unit,),
                )
            ]
        if not r["sold"]:
            if info["depreciation_risk"] == "alto" and len(attention) < 3:
                attention.append({"title": r["title"] or unit, "note": info["note"]})
            portfolio[
                (
                    r["origin"] or "anterior",
                    r["identity"][1] if r["identity"] else "sin clasificar",
                )
            ] += r["cost"]
            if info["potential"] is not None:
                total["potential"] += info["potential"]
                total["known"] += 1
                total["potential_basis"] += r["cost"]
            if info["reference"] is not None:
                total["priced"] += 1
                total["market_value"] += info["reference"]
            if info["age"] >= 30:
                total["stale"] += r["cost"]
            continue
        r.update(info)
        closed.append(r)
        for dimension, key in (
            ("categoría", r["identity"][1] if r["identity"] else None),
            ("plataforma", r["platform"]),
            ("estrategia", r["strategy"]),
        ):
            groups[
                r["origin"] or "anterior", dimension, key or "sin clasificar"
            ].append(r)
        if r["frame"] and r["origin"] == "observado":
            for model, predicted in r["frame"]["parallel"].items():
                shadow[model].append(abs(r["profit"] - predicted))
    cost = sum(r["cost"] for r in closed)

    def summary(rows):
        cost = sum(r["cost"] for r in rows)
        profit = sum(r["profit"] for r in rows)
        return {
            "closed": len(rows),
            "profit": profit,
            "roi": round(100 * profit / cost, 2) if cost else None,
            "days": round(mean(r["age"] for r in rows), 2) if rows else None,
        }

    matched = sorted(
        [r for r in closed if r["frame"] and r["origin"] == "observado"],
        key=lambda r: r["sold"],
    )
    residuals = [r["errors"]["profit"] for r in matched]
    drift = None
    if len(residuals) >= 10:
        prev = mean(map(abs, residuals[-10:-5]))
        recent = mean(map(abs, residuals[-5:]))
        drift = {
            "previous": round(prev, 2),
            "recent": round(recent, 2),
            "degraded": recent > 1.3 * prev,
            "shift": abs(median(residuals[-5:]) - median(residuals[-10:-5]))
            > max(100, prev),
        }
    counts = dict(
        db.execute("""SELECT CASE WHEN b.item IS NOT NULL THEN 'comprada'
        ELSE coalesce((SELECT kind FROM reviews WHERE prediction=p.seq ORDER BY seq DESC LIMIT 1),'pendiente') END disposition,count(*)
        FROM predictions p LEFT JOIN purchases b ON b.prediction=p.seq WHERE p.origin='observado' GROUP BY disposition""")
    )
    return summary(closed) | {
        "attention": attention,
        "realized_cost": cost,
        "potential_roi": round(100 * total["potential"] / total["potential_basis"], 2)
        if total["potential_basis"]
        else None,
        "priced": total["priced"],
        "market_value": total["market_value"] if total["priced"] else None,
        "error_series": [
            {"stamp": r["sold"], "error": r["errors"]["profit"]} for r in matched[-80:]
        ],
        "duration_series": [
            {"stamp": r["sold"], "days": r["age"], "origin": r["origin"] or "anterior"}
            for r in sorted(closed, key=lambda r: r["sold"])[-80:]
        ],
        "potential": total["potential"] if total["known"] else None,
        "known": total["known"],
        "stale": total["stale"],
        "selection": counts,
        "selection_warning": bool(counts and sum(counts.values()) > len(matched)),
        "selection_groups": [
            dict(row)
            for row in db.execute("""SELECT p.category,count(*) detected,count(i.item) bought,
         count(i.sold) closed, round(avg(json_extract(p.body,'$.score')),1) average_score,
         round(avg(CASE WHEN i.sold IS NOT NULL THEN json_extract(p.body,'$.score') END),1) closed_score
         FROM predictions p LEFT JOIN purchases b ON p.seq=b.prediction LEFT JOIN inventory i ON b.item=i.item
         WHERE p.origin='observado' GROUP BY p.category ORDER BY detected DESC LIMIT 20""")
        ],
        "open_linked": db.execute(
            "SELECT count(*) FROM purchases JOIN inventory USING(item) WHERE prediction IS NOT NULL AND sold IS NULL AND origin='observado'"
        ).fetchone()[0],
        "drift": drift,
        "concentration": [
            {"origin": o, "category": c, "cost": v}
            for (o, c), v in portfolio.most_common()
        ],
        "personal": len(matched),
        "mae": round(mean(map(abs, residuals)), 2) if matched else None,
        "parallel": [
            {"model": k, "n": len(v), "mae": round(mean(v), 2)}
            for k, v in shadow.items()
        ],
        "groups": [
            {"origin": o, "dimension": d, "key": k} | summary(rows)
            for (o, d, k), rows in groups.items()
        ],
    }

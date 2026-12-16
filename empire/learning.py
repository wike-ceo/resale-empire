"""Persistent commercial learning engine with immutable predictions and strict scope isolation."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import Field, field_validator

from .domain import Model, Money

Scope = Literal["personal", "external", "simulation", "sandbox"]
DecisionAction = Literal["detected", "discarded", "bought"]
OutcomeStatus = Literal["open", "closed", "returned", "unsold", "discarded"]
Key = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_.:-]{1,100}$")]

LEARNING_EXTENSION = """
BEGIN IMMEDIATE;
CREATE TABLE learning_schema(version INTEGER PRIMARY KEY CHECK(version=1));
INSERT INTO learning_schema VALUES(1);
CREATE TABLE decisions(
    decision_id TEXT PRIMARY KEY,
    item_id TEXT NOT NULL,
    action TEXT NOT NULL CHECK(action IN ('detected','discarded','bought')),
    discard_reason TEXT,
    data_scope TEXT NOT NULL CHECK(data_scope IN ('personal','external','simulation','sandbox')),
    product TEXT NOT NULL DEFAULT '',
    brand TEXT NOT NULL DEFAULT '',
    variant TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT '',
    platform TEXT NOT NULL DEFAULT '',
    condition TEXT NOT NULL DEFAULT '',
    price_band TEXT NOT NULL DEFAULT '',
    strategy TEXT NOT NULL DEFAULT 'equilibrada',
    predicted_buy_price INTEGER NOT NULL CHECK(predicted_buy_price>=0),
    predicted_costs INTEGER NOT NULL DEFAULT 0 CHECK(predicted_costs>=0),
    predicted_resale INTEGER NOT NULL CHECK(predicted_resale>=0),
    predicted_days INTEGER CHECK(predicted_days IS NULL OR predicted_days>=0),
    predicted_prob_30 REAL CHECK(predicted_prob_30 IS NULL OR (predicted_prob_30>=0.0 AND predicted_prob_30<=1.0)),
    predicted_margin INTEGER NOT NULL DEFAULT 0,
    predicted_score INTEGER NOT NULL DEFAULT 0,
    model_version TEXT NOT NULL DEFAULT 'v0-baseline',
    evidence_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE INDEX decisions_scope_time ON decisions(data_scope, created_at);
CREATE INDEX decisions_item ON decisions(item_id);
CREATE TABLE outcomes(
    decision_id TEXT PRIMARY KEY REFERENCES decisions(decision_id),
    item_id TEXT NOT NULL,
    data_scope TEXT NOT NULL CHECK(data_scope IN ('personal','external','simulation','sandbox')),
    actual_buy_price INTEGER CHECK(actual_buy_price IS NULL OR actual_buy_price>=0),
    actual_costs INTEGER NOT NULL DEFAULT 0 CHECK(actual_costs>=0),
    actual_repairs INTEGER NOT NULL DEFAULT 0 CHECK(actual_repairs>=0),
    actual_resale_price INTEGER CHECK(actual_resale_price IS NULL OR actual_resale_price>=0),
    actual_days INTEGER CHECK(actual_days IS NULL OR actual_days>=0),
    net_profit INTEGER,
    returned INTEGER NOT NULL DEFAULT 0 CHECK(returned IN (0,1)),
    incident TEXT,
    unsold INTEGER NOT NULL DEFAULT 0 CHECK(unsold IN (0,1)),
    status TEXT NOT NULL CHECK(status IN ('open','closed','returned','unsold','discarded')),
    closed_at TEXT,
    updated_at TEXT NOT NULL
);
CREATE INDEX outcomes_scope_status ON outcomes(data_scope, status);
CREATE TABLE model_versions(
    version TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('active','candidate','shadow','archived','experimental')),
    parent_version TEXT,
    params_json TEXT NOT NULL,
    metrics_json TEXT NOT NULL DEFAULT '{}',
    explanation TEXT NOT NULL,
    promoted_at TEXT,
    manual_override INTEGER NOT NULL DEFAULT 0 CHECK(manual_override IN (0,1))
);
CREATE TABLE model_audit(
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    stamp TEXT NOT NULL,
    version TEXT NOT NULL,
    event TEXT NOT NULL,
    detail_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE inventory_meta(
    item TEXT PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT '',
    platform TEXT NOT NULL DEFAULT '',
    condition TEXT NOT NULL DEFAULT '',
    target_price INTEGER CHECK(target_price IS NULL OR target_price>=0),
    estimated_market_value INTEGER CHECK(estimated_market_value IS NULL OR estimated_market_value>=0),
    depreciation_bps_day INTEGER NOT NULL DEFAULT 15 CHECK(depreciation_bps_day>=0 AND depreciation_bps_day<=1000),
    strategy TEXT NOT NULL DEFAULT 'equilibrada',
    notes TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);
CREATE TABLE market_exploration(
    category TEXT PRIMARY KEY,
    explored_cycles INTEGER NOT NULL DEFAULT 0,
    last_explored TEXT,
    opportunities_found INTEGER NOT NULL DEFAULT 0,
    personal_trades INTEGER NOT NULL DEFAULT 0,
    personal_profit INTEGER NOT NULL DEFAULT 0
);
COMMIT;
"""


def price_band(cents: int) -> str:
    euros = cents / 100
    if euros < 50:
        return "<50"
    if euros < 150:
        return "50-150"
    if euros < 400:
        return "150-400"
    if euros < 1000:
        return "400-1000"
    return "1000+"


def utc_stamp(value):
    if value is not None:
        moment = datetime.fromisoformat(value)
        if moment.tzinfo is None or moment > datetime.now(UTC):
            raise ValueError("Fecha sin zona o futura")
        return moment.astimezone(UTC).isoformat()
    return None


class DecisionInput(Model):
    _timestamp = field_validator("created_at")(utc_stamp)
    decision_id: Key
    item_id: Key
    action: DecisionAction
    discard_reason: Annotated[str, Field(max_length=200)] | None = None
    data_scope: Scope = "personal"
    product: Annotated[str, Field(max_length=120)] = ""
    brand: Annotated[str, Field(max_length=80)] = ""
    variant: Annotated[str, Field(max_length=80)] = ""
    category: Annotated[str, Field(max_length=80)] = ""
    platform: Annotated[str, Field(max_length=40)] = ""
    condition: Annotated[str, Field(max_length=40)] = ""
    strategy: Annotated[str, Field(max_length=40)] = "equilibrada"
    predicted_buy_price: Money
    predicted_costs: Money = 0
    predicted_resale: Money
    predicted_days: Annotated[int, Field(strict=True, ge=0, le=3650)] | None = None
    predicted_prob_30: Annotated[float, Field(ge=0.0, le=1.0)] | None = None
    predicted_margin: Annotated[
        int, Field(strict=True, ge=-1000000000, le=1000000000)
    ] = 0
    predicted_score: Annotated[int, Field(strict=True, ge=0, le=100)] = 0
    model_version: Annotated[str, Field(max_length=60)] = "v0-baseline"
    evidence: dict = Field(default_factory=dict)
    created_at: str | None = None


class OutcomeInput(Model):
    _timestamp = field_validator("closed_at")(utc_stamp)
    decision_id: Key
    actual_buy_price: Money | None = None
    actual_costs: Money = 0
    actual_repairs: Money = 0
    actual_resale_price: Money | None = None
    actual_days: Annotated[int, Field(strict=True, ge=0, le=3650)] | None = None
    returned: bool = Field(default=False, strict=True)
    incident: Annotated[str, Field(max_length=200)] | None = None
    unsold: bool = Field(default=False, strict=True)
    status: OutcomeStatus = "closed"
    closed_at: str | None = None


def ensure_learning_schema(db: sqlite3.Connection) -> None:
    exists = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='learning_schema'"
    ).fetchone()
    if not exists:
        db.executescript(LEARNING_EXTENSION)
    else:
        versions = [r[0] for r in db.execute("SELECT version FROM learning_schema")]
        if versions != [1]:
            raise RuntimeError("Versión de aprendizaje incompatible")


def record_decision(db: sqlite3.Connection, data: DecisionInput) -> dict:
    """Persist an opportunity decision with immutable original predictions."""
    if (data.action == "discarded") != bool(data.discard_reason):
        raise ValueError("Motivo de descarte incoherente")
    evidence = json.dumps(
        data.evidence, ensure_ascii=False, sort_keys=True, allow_nan=False
    )
    if len(evidence) > 8000:
        raise ValueError("Evidencia demasiado extensa")
    db.execute("BEGIN IMMEDIATE")
    if (
        data.action == "bought"
        and db.execute(
            "SELECT 1 FROM decisions WHERE data_scope=? AND item_id=? AND action='bought' AND decision_id<>?",
            (data.data_scope, data.item_id, data.decision_id),
        ).fetchone()
    ):
        raise ValueError("Compra declarada previamente")
    now = data.created_at or datetime.now(UTC).isoformat()
    band = price_band(data.predicted_buy_price)
    existing = db.execute(
        "SELECT * FROM decisions WHERE decision_id=?", (data.decision_id,)
    ).fetchone()
    if existing:
        # Original predictions are strictly immutable.
        immutable = data.model_dump(
            exclude={"action", "discard_reason", "evidence", "created_at"}
        )
        if (
            any(existing[k] != v for k, v in immutable.items())
            or existing["evidence_json"] != evidence
            or data.created_at
            and existing["created_at"] != data.created_at
            or existing["action"] == data.action
            and existing["discard_reason"] != data.discard_reason
        ):
            raise ValueError("Predicción original inmutable")
        # Allow transitioning action from detected -> discarded or bought without mutating predictions.
        if existing["action"] != data.action:
            if existing["action"] != "detected":
                raise ValueError("La decisión ya fue resuelta")
            db.execute(
                "UPDATE decisions SET action=?, discard_reason=? WHERE decision_id=?",
                (data.action, data.discard_reason, data.decision_id),
            )
            if data.action == "discarded":
                db.execute(
                    """INSERT OR IGNORE INTO outcomes(
                        decision_id, item_id, data_scope, status, updated_at
                    ) VALUES(?,?,?,'discarded',?)""",
                    (data.decision_id, data.item_id, data.data_scope, now),
                )
            elif data.action == "bought":
                db.execute(
                    """INSERT OR IGNORE INTO outcomes(
                        decision_id, item_id, data_scope, actual_buy_price, status, updated_at
                    ) VALUES(?,?,?,?,'open',?)""",
                    (
                        data.decision_id,
                        data.item_id,
                        data.data_scope,
                        None,
                        now,
                    ),
                )
            db.commit()
        return dict(
            db.execute(
                "SELECT * FROM decisions WHERE decision_id=?", (data.decision_id,)
            ).fetchone()
        )

    db.execute(
        """INSERT INTO decisions(
            decision_id, item_id, action, discard_reason, data_scope,
            product, brand, variant, category, platform, condition, price_band, strategy,
            predicted_buy_price, predicted_costs, predicted_resale, predicted_days,
            predicted_prob_30, predicted_margin, predicted_score, model_version,
            evidence_json, created_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            data.decision_id,
            data.item_id,
            data.action,
            data.discard_reason,
            data.data_scope,
            data.product,
            data.brand,
            data.variant,
            data.category,
            data.platform,
            data.condition,
            band,
            data.strategy,
            data.predicted_buy_price,
            data.predicted_costs,
            data.predicted_resale,
            data.predicted_days,
            data.predicted_prob_30,
            data.predicted_margin,
            data.predicted_score,
            data.model_version,
            evidence,
            now,
        ),
    )
    if data.action == "discarded":
        db.execute(
            """INSERT INTO outcomes(decision_id, item_id, data_scope, status, updated_at)
               VALUES(?,?,?,'discarded',?)""",
            (data.decision_id, data.item_id, data.data_scope, now),
        )
    elif data.action == "bought":
        db.execute(
            """INSERT INTO outcomes(
                decision_id, item_id, data_scope, actual_buy_price, status, updated_at
            ) VALUES(?,?,?,?,'open',?)""",
            (
                data.decision_id,
                data.item_id,
                data.data_scope,
                None,
                now,
            ),
        )
    db.commit()
    return dict(
        db.execute(
            "SELECT * FROM decisions WHERE decision_id=?", (data.decision_id,)
        ).fetchone()
    )


def record_outcome(db: sqlite3.Connection, data: OutcomeInput) -> dict:
    """Record actual commercial outcome without ever altering original predictions."""
    db.execute("BEGIN IMMEDIATE")
    decision = db.execute(
        "SELECT * FROM decisions WHERE decision_id=?", (data.decision_id,)
    ).fetchone()
    if not decision:
        raise ValueError("Decisión no encontrada")
    if decision["action"] != "bought" or data.status == "discarded":
        raise ValueError("Solo se admiten resultados de compras")
    if (
        (data.status == "closed") != (data.actual_resale_price is not None)
        or data.returned != (data.status == "returned")
        or data.unsold != (data.status == "unsold")
    ):
        raise ValueError("Resultado incompatible con el estado")
    if data.status == "open" and data.closed_at:
        raise ValueError("Operación abierta")
    now = datetime.now(UTC).isoformat()
    closed_at = data.closed_at or (None if data.status == "open" else now)
    if closed_at and closed_at < decision["created_at"]:
        raise ValueError("Resultado anterior a la decisión")
    buy_price = data.actual_buy_price
    net_profit = None
    if data.status == "returned":
        net_profit = -(data.actual_costs + data.actual_repairs)
    elif buy_price is not None and data.status in ("closed", "unsold"):
        # Unsold is a stress loss only, never a realized trade.
        net_profit = (
            (data.actual_resale_price or 0)
            - buy_price
            - data.actual_costs
            - data.actual_repairs
        )
    old = db.execute(
        "SELECT * FROM outcomes WHERE decision_id=?", (data.decision_id,)
    ).fetchone()
    if old and old["status"] != "open":
        if any(
            old[k] != v for k, v in data.model_dump(exclude_none=True).items()
        ) or any(
            old[k] != getattr(data, k)
            for k in (
                "actual_buy_price",
                "incident",
                "actual_days",
                "actual_resale_price",
            )
        ):
            raise ValueError("Resultado cerrado inmutable")
        db.commit()
        return dict(old)
    db.execute(
        """INSERT INTO outcomes(
            decision_id, item_id, data_scope, actual_buy_price, actual_costs,
            actual_repairs, actual_resale_price, actual_days, net_profit,
            returned, incident, unsold, status, closed_at, updated_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(decision_id) DO UPDATE SET
            actual_buy_price=excluded.actual_buy_price,
            actual_costs=excluded.actual_costs,
            actual_repairs=excluded.actual_repairs,
            actual_resale_price=excluded.actual_resale_price,
            actual_days=excluded.actual_days,
            net_profit=excluded.net_profit,
            returned=excluded.returned,
            incident=excluded.incident,
            unsold=excluded.unsold,
            status=excluded.status,
            closed_at=excluded.closed_at,
            updated_at=excluded.updated_at""",
        (
            data.decision_id,
            decision["item_id"],
            decision["data_scope"],
            buy_price,
            data.actual_costs,
            data.actual_repairs,
            data.actual_resale_price,
            data.actual_days,
            net_profit,
            1 if data.returned else 0,
            data.incident,
            1 if data.unsold else 0,
            data.status,
            closed_at,
            now,
        ),
    )
    if (
        decision["category"]
        and decision["data_scope"] == "personal"
        and data.status == "closed"
        and net_profit is not None
    ):
        db.execute(
            """INSERT INTO market_exploration(category, personal_trades, personal_profit)
               VALUES(?, 1, ?)
               ON CONFLICT(category) DO UPDATE SET
                 personal_trades=personal_trades+1,
                 personal_profit=personal_profit+excluded.personal_profit""",
            (decision["category"], net_profit),
        )
    db.commit()
    return dict(
        db.execute(
            "SELECT * FROM outcomes WHERE decision_id=?", (data.decision_id,)
        ).fetchone()
    )


def prediction_errors(
    db: sqlite3.Connection, *, data_scope: Scope = "personal"
) -> dict:
    """Compare immutable original predictions against finalized outcomes in one scope."""
    rows = db.execute(
        """SELECT d.*, o.actual_buy_price, o.actual_costs, o.actual_repairs,
                  o.actual_resale_price, o.actual_days, o.net_profit,
                  o.returned, o.unsold, o.status AS outcome_status, o.closed_at
           FROM decisions d
           LEFT JOIN outcomes o ON o.decision_id = d.decision_id
           WHERE d.data_scope = ?
           ORDER BY d.created_at ASC""",
        (data_scope,),
    ).fetchall()

    counts = {
        "detected": 0,
        "discarded": 0,
        "bought_open": 0,
        "closed_sales": 0,
        "returned": 0,
        "unsold": 0,
    }
    resale_errors = []
    cost_errors = []
    days_errors = []
    profit_errors = []
    brier_terms = []

    for r in rows:
        action = r["action"]
        status = r["outcome_status"]
        if action == "discarded":
            # Never interpret discarded as a failed operation.
            counts["discarded"] += 1
            continue
        if action == "detected" and status is None:
            counts["detected"] += 1
            continue
        if action == "bought" and (status is None or status == "open"):
            # Never interpret accepted/bought as a successful sale.
            counts["bought_open"] += 1
            continue
        if status == "returned":
            counts["returned"] += 1
        elif status == "unsold":
            counts["unsold"] += 1
        elif status == "closed":
            counts["closed_sales"] += 1
            if r["actual_resale_price"] is not None:
                resale_errors.append(r["actual_resale_price"] - r["predicted_resale"])
            actual_total_costs = (r["actual_costs"] or 0) + (r["actual_repairs"] or 0)
            cost_errors.append(actual_total_costs - r["predicted_costs"])
            if r["actual_days"] is not None and r["predicted_days"] is not None:
                days_errors.append(r["actual_days"] - r["predicted_days"])
            if r["net_profit"] is not None:
                profit_errors.append(r["net_profit"] - r["predicted_margin"])
            if r["predicted_prob_30"] is not None and r["actual_days"] is not None:
                sold_30 = 1.0 if r["actual_days"] <= 30 else 0.0
                brier_terms.append((r["predicted_prob_30"] - sold_30) ** 2)

    def _stats(vals: list[int | float]) -> dict | None:
        if not vals:
            return None
        n = len(vals)
        mae = sum(abs(v) for v in vals) / n
        bias = sum(vals) / n
        return {"n": n, "mae": round(mae, 2), "bias": round(bias, 2)}

    return {
        "data_scope": data_scope,
        "counts": counts,
        "resale_error": _stats(resale_errors),
        "cost_error": _stats(cost_errors),
        "days_error": _stats(days_errors),
        "profit_error": _stats(profit_errors),
        "brier_30": round(sum(brier_terms) / len(brier_terms), 5)
        if brier_terms
        else None,
    }


def list_decisions(
    db: sqlite3.Connection, *, data_scope: Scope = "personal", limit: int = 100
) -> list[dict]:
    rows = db.execute(
        """SELECT d.*, o.status AS outcome_status, o.net_profit, o.actual_resale_price,
                  o.actual_days, o.returned, o.unsold, o.incident, o.closed_at
           FROM decisions d
           LEFT JOIN outcomes o ON o.decision_id = d.decision_id
           WHERE d.data_scope = ?
           ORDER BY d.created_at DESC
           LIMIT ?""",
        (data_scope, max(1, min(limit, 500))),
    ).fetchall()
    return [dict(r) for r in rows]

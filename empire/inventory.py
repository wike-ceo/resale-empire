"""Intelligent inventory tracking and explainable pricing/liquidation recommendations. Never modifies external listings."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from typing import Annotated

from pydantic import Field

from .domain import Model, Money, Settings


class InventoryMetaInput(Model):
    item: Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")]
    title: Annotated[str, Field(max_length=150)] = ""
    category: Annotated[str, Field(max_length=80)] = ""
    platform: Annotated[str, Field(max_length=40)] = ""
    condition: Annotated[str, Field(max_length=40)] = ""
    target_price: Money | None = None
    estimated_market_value: Money | None = None
    depreciation_bps_day: Annotated[int, Field(strict=True, ge=0, le=1000)] = 15
    strategy: Annotated[str, Field(max_length=40)] = "equilibrada"
    notes: Annotated[str, Field(max_length=400)] = ""


def upsert_inventory_meta(db: sqlite3.Connection, meta: InventoryMetaInput) -> dict:
    db.execute("BEGIN IMMEDIATE")
    if not db.execute("SELECT 1 FROM inventory WHERE item=?", (meta.item,)).fetchone():
        raise ValueError("Unidad inexistente")
    now = datetime.now(UTC).isoformat()
    db.execute(
        """INSERT INTO inventory_meta(
            item, title, category, platform, condition, target_price,
            estimated_market_value, depreciation_bps_day, strategy, notes, updated_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(item) DO UPDATE SET
            title=excluded.title,
            category=excluded.category,
            platform=excluded.platform,
            condition=excluded.condition,
            target_price=excluded.target_price,
            estimated_market_value=excluded.estimated_market_value,
            depreciation_bps_day=excluded.depreciation_bps_day,
            strategy=excluded.strategy,
            notes=excluded.notes,
            updated_at=excluded.updated_at""",
        (
            meta.item,
            meta.title,
            meta.category,
            meta.platform,
            meta.condition,
            meta.target_price,
            meta.estimated_market_value,
            meta.depreciation_bps_day,
            meta.strategy,
            meta.notes,
            now,
        ),
    )
    db.commit()
    return dict(
        db.execute("SELECT * FROM inventory_meta WHERE item=?", (meta.item,)).fetchone()
    )


def analyze_inventory(
    db: sqlite3.Connection, cfg: Settings, *, now: datetime | None = None
) -> dict:
    """Compatibility view over the same cost and recommendation policy as the ledger."""
    from . import calibration, catalog, commercial
    from .storage import Store

    if not db.in_transaction:
        db.execute("BEGIN")
    now = now or datetime.now(UTC)
    values = catalog.analyze(db, Store.live_items(db), cfg)
    items = []
    for r in calibration.linked(db):
        info = commercial.stock_plan(r, values.get(r["item"]), cfg, now)
        action = {
            "Venta": "cerrado",
            "Evaluar": "liquidar inventario",
            "Reducir": "reducir precio",
            "Cambiar": "cambiar estrategia",
            "Mantener": "mantener precio",
        }.get(info["note"].split()[0], "revisar descripción o estado")
        items.append(
            {
                "item": r["item"],
                "title": r["title"] or r["item"],
                "category": r["identity"][1]
                if r["identity"]
                else r["declared_category"],
                "platform": r["platform"] or r["declared_platform"],
                "condition": r["condition"],
                "status": "vendido" if r["sold"] else "en_inventario",
                "days_in_inventory": int(info["age"]),
                "total_cost": r["cost"],
                "break_even_price": info["break_even"],
                "target_price": info["target"],
                "market_value_initial": info["declared"],
                "market_value_current": info["reference"],
                "potential_profit": info["potential"],
                "realized_profit": r.get("profit"),
                "depreciation_risk": info["depreciation_risk"],
                "strategy": info["strategy"],
                "recommendation": {
                    "action": action,
                    "reason": info["note"],
                    "auto_applied": False,
                    "suggested_price": info["suggestion"],
                },
            }
        )
    opened = [i for i in items if i["status"] == "en_inventario"]
    known = [i["potential_profit"] for i in opened if i["potential_profit"] is not None]
    return {
        "items": items,
        "summary": {
            "open_count": len(opened),
            "closed_count": len(items) - len(opened),
            "immobilized_capital": sum(i["total_cost"] for i in opened),
            "potential_profit": sum(known) if known else None,
            "known": len(known),
            "realized_profit": sum(i["realized_profit"] or 0 for i in items),
            "avg_days_in_inventory": round(
                sum(i["days_in_inventory"] for i in opened) / len(opened), 1
            )
            if opened
            else None,
        },
    }

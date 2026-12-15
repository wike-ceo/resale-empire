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


def _recommend(
    days_in_stock: int,
    cost: int,
    break_even: int,
    target_price: int,
    market_value: int,
    depreciation_risk: str,
) -> dict:
    """Generate an explainable inventory action. Never auto-edits external listings."""
    if days_in_stock >= 60 or (market_value < break_even and days_in_stock >= 21):
        suggested = max(int(break_even * 0.90), min(market_value, break_even))
        return {
            "action": "liquidar inventario",
            "suggested_price": suggested,
            "auto_applied": False,
            "reason": (
                f"Antigüedad elevada ({days_in_stock} días) o valor de mercado ({market_value}) "
                f"por debajo del punto de equilibrio ({break_even}). Priorizar recuperación de liquidez."
            ),
        }
    if days_in_stock >= 30 and target_price > market_value:
        suggested = max(break_even, market_value)
        return {
            "action": "reducir precio",
            "suggested_price": suggested,
            "auto_applied": False,
            "reason": (
                f"Precio objetivo ({target_price}) supera el valor de mercado estimado ({market_value}) "
                f"tras {days_in_stock} días. Ajuste propuesto respetando el equilibrio ({break_even})."
            ),
        }
    if days_in_stock >= 21 and target_price <= market_value:
        return {
            "action": "revisar descripción o estado",
            "suggested_price": target_price,
            "auto_applied": False,
            "reason": (
                f"El precio ({target_price}) es competitivo frente al mercado ({market_value}), "
                f"pero lleva {days_in_stock} días sin venta. Revisar fotos, título o estado declarado."
            ),
        }
    if depreciation_risk == "alto" and days_in_stock >= 14:
        return {
            "action": "cambiar estrategia",
            "suggested_price": max(break_even, int(target_price * 0.95)),
            "auto_applied": False,
            "reason": (
                f"Riesgo alto de depreciación tras {days_in_stock} días. "
                "Considerar venta rápida o plataforma alternativa."
            ),
        }
    return {
        "action": "mantener precio",
        "suggested_price": target_price,
        "auto_applied": False,
        "reason": (
            f"Rotación dentro de plazo ({days_in_stock} días) con margen positivo "
            f"sobre el punto de equilibrio ({break_even})."
        ),
    }


def analyze_inventory(
    db: sqlite3.Connection, cfg: Settings, *, now: datetime | None = None
) -> dict:
    """Compute intelligent inventory metrics and explainable recommendations."""
    ref_now = now or datetime.now(UTC)
    rows = db.execute(
        """SELECT i.item, i.cost, i.bought, i.proceeds, i.sold,
                  m.title, m.category, m.platform, m.condition,
                  m.target_price, m.estimated_market_value, m.depreciation_bps_day,
                  m.strategy, m.notes
           FROM inventory i
           LEFT JOIN inventory_meta m ON m.item = i.item
           ORDER BY i.bought ASC"""
    ).fetchall()

    selling_fee = cfg.selling
    items = []
    immobilized_total = 0
    potential_profit_total = 0
    realized_profit_total = 0

    for r in rows:
        bought_dt = datetime.fromisoformat(r["bought"]) if r["bought"] else ref_now
        if bought_dt.tzinfo is None:
            bought_dt = bought_dt.replace(tzinfo=UTC)
        is_sold = r["proceeds"] is not None
        end_dt = datetime.fromisoformat(r["sold"]) if is_sold and r["sold"] else ref_now
        if end_dt.tzinfo is None:
            end_dt = end_dt.replace(tzinfo=UTC)
        days = max(0, int((end_dt - bought_dt).total_seconds() // 86400))

        cost = r["cost"]
        break_even = cost + selling_fee
        dep_bps = (
            r["depreciation_bps_day"] if r["depreciation_bps_day"] is not None else 15
        )
        base_market = (
            r["estimated_market_value"]
            if r["estimated_market_value"] is not None
            else int(break_even * 1.25)
        )
        # Depreciated market value over time.
        dep_factor = max(0.5, 1.0 - (dep_bps * days / 10_000))
        evolved_market = max(1, round(base_market * dep_factor))
        target_price = (
            r["target_price"] if r["target_price"] is not None else evolved_market
        )

        if dep_bps >= 30 or days >= 45:
            dep_risk = "alto"
        elif dep_bps >= 15 or days >= 21:
            dep_risk = "medio"
        else:
            dep_risk = "bajo"

        if is_sold:
            realized = r["proceeds"] - cost
            realized_profit_total += realized
            potential = 0
            recommendation = {
                "action": "cerrado",
                "suggested_price": r["proceeds"],
                "auto_applied": False,
                "reason": "Operación vendida y contabilizada.",
            }
        else:
            realized = None
            potential = target_price - break_even
            immobilized_total += cost
            potential_profit_total += potential
            recommendation = _recommend(
                days, cost, break_even, target_price, evolved_market, dep_risk
            )

        items.append(
            {
                "item": r["item"],
                "title": r["title"] or r["item"],
                "category": r["category"] or "",
                "platform": r["platform"] or "",
                "condition": r["condition"] or "",
                "status": "vendido" if is_sold else "en_inventario",
                "days_in_inventory": days,
                "total_cost": cost,
                "break_even_price": break_even,
                "target_price": target_price,
                "market_value_initial": base_market,
                "market_value_current": evolved_market,
                "potential_profit": potential,
                "realized_profit": realized,
                "depreciation_risk": dep_risk,
                "strategy": r["strategy"] or "equilibrada",
                "recommendation": recommendation,
            }
        )

    open_items = [x for x in items if x["status"] == "en_inventario"]
    avg_age = (
        round(sum(x["days_in_inventory"] for x in open_items) / len(open_items), 1)
        if open_items
        else 0.0
    )
    return {
        "summary": {
            "open_count": len(open_items),
            "closed_count": len(items) - len(open_items),
            "immobilized_capital": immobilized_total,
            "potential_profit": potential_profit_total,
            "realized_profit": realized_profit_total,
            "avg_days_in_inventory": avg_age,
        },
        "items": items,
    }

"""Independent chronological commercial simulator. Strictly isolated from real accounting, zero future leakage."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from heapq import heappop, heappush
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, model_validator

from .domain import Model, Money
from .simulation import Wallet, commission

StrategyName = Literal[
    "conservadora", "equilibrada", "rotacion_rapida", "solo_efectivo"
]


class SimEvent(Model):
    event_id: Annotated[str, Field(pattern=r"^[a-zA-Z0-9_.:-]{1,80}$")]
    observed_at: AwareDatetime
    available_at: AwareDatetime
    category: Annotated[str, Field(max_length=80)] = ""
    buy_cost: Money = Field(gt=0)
    estimated_resale: Money = Field(gt=0)
    actual_resale: Money | None = None
    actual_days: Annotated[int, Field(strict=True, ge=0, le=3650)] | None = None
    commission_bps: Annotated[int, Field(strict=True, ge=0, le=5000)] = 500
    repair_cost: Money = 0
    fill_probability: Annotated[float, Field(ge=0.0, le=1.0)] = 0.75
    sale_probability: Annotated[float, Field(ge=0.0, le=1.0)] = 0.80
    market_shift_mult: Annotated[float, Field(ge=0.3, le=2.0)] = 1.0
    score: Annotated[int, Field(strict=True, ge=0, le=100)] = 70

    @model_validator(mode="after")
    def order(self):
        if self.available_at < self.observed_at or self.available_at.year > 9988:
            raise ValueError("Tiempo de conocimiento inválido")
        return self


class SimulationConfig(Model):
    virtual_capital: Money = Field(default=100_000, gt=0)
    reserve: Money = 20_000
    strategy: StrategyName = "equilibrada"
    max_category_share: Annotated[float, Field(gt=0.0, le=1.0)] = 0.50
    seed: Annotated[str, Field(max_length=40)] = "default"


def _deterministic_draw(seed: str, key: str) -> float:
    digest = hashlib.sha256(f"{seed}:{key}".encode()).digest()
    return int.from_bytes(digest[:4], "big") / 2**32


def _strategy_rules(strategy: StrategyName) -> dict:
    if strategy == "solo_efectivo":
        return {"min_score": 101, "min_roi": 9.99, "max_single_share": 0.0}
    if strategy == "conservadora":
        return {"min_score": 75, "min_roi": 0.25, "max_single_share": 0.30}
    if strategy == "rotacion_rapida":
        return {"min_score": 60, "min_roi": 0.12, "max_single_share": 0.35}
    return {"min_score": 65, "min_roi": 0.18, "max_single_share": 0.40}


def simulate_chronological(
    events: list[SimEvent],
    cfg: SimulationConfig,
    *,
    as_of: str | None = None,
) -> dict:
    """Replay historical opportunities chronologically without future leakage or real ledger writes."""
    cutoff = datetime.fromisoformat(as_of) if isinstance(as_of, str) else as_of
    if cutoff and cutoff.tzinfo is None:
        raise ValueError("Se requiere zona horaria")
    eligible = sorted(
        (e for e in events if cutoff is None or e.available_at <= cutoff),
        key=lambda e: (e.available_at, e.observed_at, e.event_id),
    )
    if len({e.event_id for e in eligible}) != len(eligible):
        raise ValueError("Evento repetido")
    rules = _strategy_rules(cfg.strategy)
    book = Wallet(cfg.virtual_capital)
    closes = []
    closed_trades = []
    curve = []
    skipped_unfilled = skipped_strategy = 0

    def settle(through):
        while closes and (through is None or closes[0][0] <= through):
            when, unit, ev = heappop(closes)
            raw = round(ev.actual_resale * ev.market_shift_mult)
            charge = commission(raw, ev.commission_bps)
            profit = book.sell(unit, raw, charge)
            curve.append(
                {"stamp": when.isoformat(), "cash": book.cash, "locked": book.locked}
            )
            closed_trades.append(
                {
                    "event_id": unit,
                    "category": ev.category,
                    "buy_cost": ev.buy_cost,
                    "repair_cost": ev.repair_cost,
                    "resale": raw,
                    "commission": charge,
                    "profit": profit,
                    "days": ev.actual_days,
                    "settled_at": when.isoformat(),
                }
            )

    for ev in eligible:
        settle(ev.available_at)
        # Repair is a declared, known budget. Future proceeds are unavailable until settlement.
        cost = ev.buy_cost + ev.repair_cost
        cat = ev.category.casefold()
        roi = (
            ev.estimated_resale
            - commission(ev.estimated_resale, ev.commission_bps)
            - cost
        ) / cost
        if (
            ev.score < rules["min_score"]
            or roi < rules["min_roi"]
            or cost > book.cash - cfg.reserve
            or cost > cfg.virtual_capital * rules["max_single_share"]
            or book.exposure.get(cat, 0) + cost
            > cfg.virtual_capital * cfg.max_category_share
        ):
            skipped_strategy += 1
            continue
        if _deterministic_draw(cfg.seed, f"fill:{ev.event_id}") >= ev.fill_probability:
            skipped_unfilled += 1
            continue
        book.buy(ev.event_id, cat, ev.buy_cost)
        book.repair(ev.event_id, ev.repair_cost)
        curve.append(
            {
                "stamp": ev.available_at.astimezone(UTC).isoformat(),
                "cash": book.cash,
                "locked": book.locked,
            }
        )
        if (
            ev.actual_days is not None
            and ev.actual_resale is not None
            and _deterministic_draw(cfg.seed, f"sale:{ev.event_id}")
            < ev.sale_probability
        ):
            heappush(
                closes,
                (
                    ev.available_at.astimezone(UTC) + timedelta(days=ev.actual_days),
                    ev.event_id,
                    ev,
                ),
            )
    settle(cutoff)
    return {
        "isolated_from_ledger": True,
        "simulation": True,
        "assumptions": "Hipótesis de ejecución y venta. Coste de reparación conocido al inicio.",
        "strategy": cfg.strategy,
        "as_of": as_of,
        "events_considered": len(eligible),
        "events_excluded_future": len(events) - len(eligible),
        "virtual_capital_initial": cfg.virtual_capital,
        "virtual_cash_final": book.cash,
        "immobilized_capital": book.locked,
        "closed_trades": len(closed_trades),
        "open_unsold_positions": len(book.stock),
        "skipped_unfilled": skipped_unfilled,
        "skipped_strategy": skipped_strategy,
        "total_commissions": book.fees,
        "total_repairs": book.repairs,
        "realized_profit": book.realized,
        "realized_roi": round(book.realized / cfg.virtual_capital, 4),
        "max_drawdown": book.drawdown,
        "trades": closed_trades,
        "stock": book.stock,
        "curve": curve,
    }


def compare_strategies(
    events: list[SimEvent],
    virtual_capital: int = 100_000,
    reserve: int = 20_000,
    as_of: str | None = None,
    config: SimulationConfig | None = None,
) -> dict[str, dict]:
    """Compare all built-in strategies on the same chronological history."""
    strategies: tuple[StrategyName, ...] = (
        "conservadora",
        "equilibrada",
        "rotacion_rapida",
        "solo_efectivo",
    )
    return {
        name: simulate_chronological(
            events,
            config.model_copy(update={"strategy": name})
            if config
            else SimulationConfig(
                virtual_capital=virtual_capital,
                reserve=reserve,
                strategy=name,
            ),
            as_of=as_of,
        )
        for name in strategies
    }

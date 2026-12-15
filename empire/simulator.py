"""Independent chronological commercial simulator. Strictly isolated from real accounting, zero future leakage."""

from __future__ import annotations

import hashlib
from typing import Annotated, Literal

from pydantic import Field

from .domain import Model, Money

StrategyName = Literal[
    "conservadora", "equilibrada", "rotacion_rapida", "solo_efectivo"
]


class SimEvent(Model):
    event_id: Annotated[str, Field(pattern=r"^[a-zA-Z0-9_.:-]{1,80}$")]
    observed_at: str
    available_at: str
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


class SimulationConfig(Model):
    virtual_capital: Money = Field(default=100_000, gt=0)
    reserve: Money = 20_000
    strategy: StrategyName = "equilibrada"
    max_category_share: Annotated[float, Field(gt=0.0, le=1.0)] = 0.50
    seed: Annotated[str, Field(max_length=40)] = "default"


def _deterministic_draw(seed: str, key: str) -> float:
    digest = hashlib.sha256(f"{seed}:{key}".encode()).digest()
    return int.from_bytes(digest[:4], "big") / 0xFFFFFFFF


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
    # Strict temporal filter: exclude any event whose knowledge timestamp is after as_of.
    eligible = [e for e in events if as_of is None or e.available_at <= as_of]
    # Sort strictly by knowledge timestamp (available_at), then observed_at, then event_id.
    eligible.sort(key=lambda e: (e.available_at, e.observed_at, e.event_id))

    rules = _strategy_rules(cfg.strategy)
    cash = cfg.virtual_capital
    open_positions: list[dict] = []
    closed_trades: list[dict] = []
    skipped_unfilled = 0
    skipped_strategy = 0
    unsold_losses = 0
    total_commissions = 0
    total_repairs = 0
    peak_capital = cash
    max_drawdown = 0

    for ev in eligible:
        # Decision uses ONLY information known at ev.available_at (buy_cost, estimated_resale, score).
        est_commission = round(ev.estimated_resale * ev.commission_bps / 10_000)
        est_margin = ev.estimated_resale - ev.buy_cost - est_commission
        est_roi = est_margin / max(1, ev.buy_cost)
        spendable = max(0, cash - cfg.reserve)

        if (
            ev.score < rules["min_score"]
            or est_roi < rules["min_roi"]
            or ev.buy_cost > spendable
            or ev.buy_cost > round(cfg.virtual_capital * rules["max_single_share"])
        ):
            skipped_strategy += 1
            continue

        # Category concentration check on currently open virtual inventory.
        cat_open = sum(
            p["buy_cost"] for p in open_positions if p["category"] == ev.category
        )
        if ev.category and (cat_open + ev.buy_cost) > round(
            cfg.virtual_capital * cfg.max_category_share
        ):
            skipped_strategy += 1
            continue

        # Do NOT assume every detected opportunity could be bought.
        if _deterministic_draw(cfg.seed, f"fill:{ev.event_id}") > ev.fill_probability:
            skipped_unfilled += 1
            continue

        # Execute virtual purchase.
        cash -= ev.buy_cost
        total_repairs += ev.repair_cost
        cash = max(0, cash - ev.repair_cost)

        # Do NOT assume every bought item sells at estimated price.
        sold = (
            _deterministic_draw(cfg.seed, f"sale:{ev.event_id}") <= ev.sale_probability
        )
        if not sold or (
            ev.actual_resale is None
            and ev.sale_probability < 1.0
            and ev.actual_days is None
        ):
            open_positions.append(
                {
                    "event_id": ev.event_id,
                    "category": ev.category,
                    "buy_cost": ev.buy_cost + ev.repair_cost,
                }
            )
            unsold_losses += 1
        else:
            raw_resale = (
                ev.actual_resale
                if ev.actual_resale is not None
                else round(ev.estimated_resale * ev.market_shift_mult)
            )
            commission = round(raw_resale * ev.commission_bps / 10_000)
            total_commissions += commission
            net_proceeds = max(0, raw_resale - commission)
            cash += net_proceeds
            profit = net_proceeds - ev.buy_cost - ev.repair_cost
            closed_trades.append(
                {
                    "event_id": ev.event_id,
                    "category": ev.category,
                    "buy_cost": ev.buy_cost,
                    "repair_cost": ev.repair_cost,
                    "resale": raw_resale,
                    "commission": commission,
                    "profit": profit,
                    "days": ev.actual_days,
                }
            )

        immobilized = sum(p["buy_cost"] for p in open_positions)
        equity = cash + immobilized
        if equity > peak_capital:
            peak_capital = equity
        dd = peak_capital - equity
        if dd > max_drawdown:
            max_drawdown = dd

    immobilized = sum(p["buy_cost"] for p in open_positions)
    realized_profit = sum(t["profit"] for t in closed_trades)
    roi = (
        round(realized_profit / cfg.virtual_capital, 4)
        if cfg.virtual_capital > 0
        else 0.0
    )
    return {
        "isolated_from_ledger": True,
        "strategy": cfg.strategy,
        "as_of": as_of,
        "events_considered": len(eligible),
        "events_excluded_future": len(events) - len(eligible),
        "virtual_capital_initial": cfg.virtual_capital,
        "virtual_cash_final": cash,
        "immobilized_capital": immobilized,
        "closed_trades": len(closed_trades),
        "open_unsold_positions": len(open_positions),
        "skipped_unfilled": skipped_unfilled,
        "skipped_strategy": skipped_strategy,
        "total_commissions": total_commissions,
        "total_repairs": total_repairs,
        "realized_profit": realized_profit,
        "realized_roi": roi,
        "max_drawdown": max_drawdown,
        "trades": closed_trades,
    }


def compare_strategies(
    events: list[SimEvent],
    virtual_capital: int = 100_000,
    reserve: int = 20_000,
    as_of: str | None = None,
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
            SimulationConfig(
                virtual_capital=virtual_capital,
                reserve=reserve,
                strategy=name,
            ),
            as_of=as_of,
        )
        for name in strategies
    }

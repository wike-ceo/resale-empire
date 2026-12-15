"""Capital growth optimizer, multi-capital scenarios, stress tests, and exact vs approximate comparison."""

from __future__ import annotations

from collections import defaultdict

from .market import normalize, scope
from .portfolio import allocate

STANDARD_SCENARIOS_CENTS = (10_000, 25_000, 50_000, 100_000, 200_000, 500_000)


def _concentration_hhi(picks: list[dict]) -> float:
    total = sum(p["cost"] for p in picks)
    if total <= 0:
        return 0.0
    by_cat: dict[str, int] = defaultdict(int)
    for p in picks:
        by_cat[p["category"]] += p["cost"]
    return round(sum((v / total) ** 2 for v in by_cat.values()), 4)


def _correlation_penalty(
    picks: list[dict], correlations: dict[tuple[str, str], float] | None
) -> float:
    """Compute empirical correlation penalty when pairwise evidence exists."""
    if not correlations or len(picks) < 2:
        return 0.0
    penalties = []
    for i in range(len(picks)):
        for j in range(i + 1, len(picks)):
            a, b = picks[i]["category"], picks[j]["category"]
            key = (a, b) if (a, b) in correlations else (b, a)
            if key in correlations and correlations[key] > 0:
                penalties.append(correlations[key])
    if not penalties:
        return 0.0
    return round(min(0.35, sum(penalties) / len(penalties) * 0.25), 4)


def exact_allocate(candidates: list[dict], cash: int, cfg, max_items: int = 18) -> dict:
    """Exact 0/1 portfolio solver via branch-and-bound on manageable sets (N <= max_items)."""
    free = max(0, cash - cfg.reserve)
    caps = {
        normalize(k): rule.allocation
        for k, rule in cfg.category_limits.items()
        if rule.allocation is not None
    }
    options = []
    for offer in candidates:
        cat = normalize(offer["category"])
        lim = scope(cfg, cat)
        cost = offer["cost"]
        point = offer["forecast"]["horizons"]["30"]
        if not point:
            continue
        if cost > min(free, lim.budget, caps.get(cat, free)) or offer["margin"] <= 0:
            continue
        median_days = offer["forecast"]["median"]
        days = max(1, median_days) if median_days is not None else 30
        hurdle = round(cost * cfg.hurdle_bps * min(days, 30) / 300000)
        conservative = offer["margin"] * (point["low"] + point["probability"]) / 2
        utility = (
            conservative * (1 + 7 / (7 + days)) * (1 - offer["risk_penalty"]) - hurdle
        )
        if utility <= 0:
            continue
        options.append(
            {
                "id": offer["id"],
                "category": cat,
                "cost": cost,
                "utility": round(utility, 2),
                "expected": round(point["probability"] * offer["margin"]),
            }
        )

    options.sort(key=lambda i: (-i["utility"] / i["cost"], i["id"]))

    if len(options) > max_items:
        return {
            "exact": False,
            "reason": f"Conjunto supera el límite exacto de {max_items} elementos ({len(options)})",
            "utility": None,
            "cost": None,
            "pick_ids": [],
        }

    # Precompute suffix upper bounds for branch-and-bound.
    n = len(options)
    suffix = [0.0] * (n + 1)
    for i in range(n - 1, -1, -1):
        suffix[i] = suffix[i + 1] + options[i]["utility"]

    best_utility = 0.0
    best_cost = 0
    best_chosen: tuple[int, ...] = ()

    def dfs(
        idx: int, cur_u: float, cur_c: int, exp: dict[str, int], chosen: tuple[int, ...]
    ):
        nonlocal best_utility, best_cost, best_chosen
        if cur_u > best_utility or (cur_u == best_utility and cur_c < best_cost):
            best_utility = cur_u
            best_cost = cur_c
            best_chosen = chosen
        if idx == n or cur_u + suffix[idx] <= best_utility:
            return
        opt = options[idx]
        cat = opt["category"]
        paid = exp.get(cat, 0)
        cap = caps.get(cat, free)
        if cur_c + opt["cost"] <= free and paid + opt["cost"] <= cap:
            u = opt["utility"] * (0.90 if paid else 1.0)
            exp[cat] = paid + opt["cost"]
            dfs(idx + 1, cur_u + u, cur_c + opt["cost"], exp, (*chosen, idx))
            if paid:
                exp[cat] = paid
            else:
                del exp[cat]
        dfs(idx + 1, cur_u, cur_c, exp, chosen)

    dfs(0, 0.0, 0, {}, ())
    return {
        "exact": True,
        "evaluated_options": n,
        "utility": round(best_utility, 2),
        "cost": best_cost,
        "pick_ids": [options[i]["id"] for i in best_chosen],
    }


def analyze_scenario(
    candidates: list[dict],
    capital_cents: int,
    cfg,
    *,
    immobilized_cents: int = 0,
    correlations: dict[tuple[str, str], float] | None = None,
    holding_bps_day: int = 5,
    depreciation_bps_day: int = 10,
) -> dict:
    """Read-only capital allocation analysis for a given capital level. Never modifies real balance."""
    alloc = allocate(candidates, capital_cents, cfg)
    picks = alloc["picks"]
    invested = alloc["cost"]
    expected_profit = alloc["expected"]
    hhi = _concentration_hhi(picks)
    corr_pen = _correlation_penalty(picks, correlations)
    avg_days = (
        round(
            sum(max(1, p["days"] if p["days"] is not None else 30) for p in picks)
            / len(picks),
            1,
        )
        if picks
        else 0.0
    )
    holding_cost = round(invested * holding_bps_day * avg_days / 10_000)
    depreciation_est = round(invested * depreciation_bps_day * avg_days / 10_000)
    adjusted_expected = round(
        (expected_profit - holding_cost - depreciation_est) * (1.0 - corr_pen)
    )

    roi_per_euro = round(adjusted_expected / invested, 4) if invested > 0 else 0.0
    roi_per_day = (
        round(adjusted_expected / max(1.0, avg_days), 2) if invested > 0 else 0.0
    )
    accumulated_risk = (
        round(sum(p["risk_penalty"] * p["cost"] for p in picks) / invested, 4)
        if invested > 0
        else 0.0
    )

    # Loss simulation: 20% resale drop across basket or worst single-item total loss.
    drop_20_loss = round(sum(round((p["cost"] + p["margin"]) * 0.20) for p in picks))
    worst_single_loss = max((p["cost"] for p in picks), default=0)

    # Reinvestment vs cash preservation comparison.
    reinvest_vs_cash = {
        "reinvest_net_expected": adjusted_expected,
        "cash_preservation_net": 0,
        "cash_preserved_after_buy": capital_cents - invested,
        "reserve_respected": (capital_cents - invested)
        >= min(capital_cents, cfg.reserve),
        "recommendation": (
            "reinvierte parcialmente respetando reserva"
            if adjusted_expected > 0 and picks
            else "conservar efectivo"
        ),
    }

    exact = exact_allocate(candidates, capital_cents, cfg)
    approx_gap = None
    if exact["exact"] and exact["utility"] is not None:
        approx_gap = round(exact["utility"] - alloc["utility"], 2)

    return {
        "capital": capital_cents,
        "reserve": cfg.reserve,
        "spendable": alloc["available"],
        "immobilized_existing": immobilized_cents,
        "invested": invested,
        "remaining_cash": capital_cents - invested,
        "picks_count": len(picks),
        "pick_ids": [p["id"] for p in picks],
        "expected_profit": expected_profit,
        "holding_cost_est": holding_cost,
        "depreciation_est": depreciation_est,
        "correlation_penalty": corr_pen,
        "adjusted_expected_profit": adjusted_expected,
        "roi_per_euro": roi_per_euro,
        "roi_per_day_cents": roi_per_day,
        "concentration_hhi": hhi,
        "accumulated_risk": accumulated_risk,
        "stress_test": {
            "resale_drop_20pct_impact": -drop_20_loss,
            "worst_single_item_loss": -worst_single_loss,
        },
        "reinvest_vs_cash": reinvest_vs_cash,
        "exact_comparison": {
            "exact_available": exact["exact"],
            "exact_utility": exact["utility"],
            "approx_utility": alloc["utility"],
            "utility_gap": approx_gap,
        },
        "guaranteed_growth": False,
        "note": "Escenario de solo lectura. No proyecta crecimiento garantizado ni modifica el saldo real.",
    }


def multi_capital_scenarios(
    candidates: list[dict],
    cfg,
    *,
    capitals: tuple[int, ...] = STANDARD_SCENARIOS_CENTS,
    immobilized_cents: int = 0,
    correlations: dict[tuple[str, str], float] | None = None,
) -> list[dict]:
    """Analyze standard capital tiers (100€, 250€, 500€, 1000€, 2000€, 5000€+) without altering real balance."""
    return [
        analyze_scenario(
            candidates,
            cap,
            cfg,
            immobilized_cents=immobilized_cents,
            correlations=correlations,
        )
        for cap in capitals
    ]

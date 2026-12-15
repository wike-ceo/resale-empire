"""Simulate one purchase per distinct unit, never write ledger entries."""

from .market import normalize, scope


def allocate(candidates, cash, cfg):
    """Bounded beam over 0/1 portfolios. All inputs are in cents."""
    free = max(0, cash - cfg.reserve)
    caps = {
        normalize(k): rule.allocation
        for k, rule in cfg.category_limits.items()
        if rule.allocation is not None
    }
    options = []
    unsupported = 0
    for offer in candidates:
        cat = normalize(offer["category"])
        limits = scope(cfg, cat)
        cost = offer["cost"]
        point = offer["forecast"]["horizons"]["30"]
        if not point:
            unsupported += 1
            continue
        if cost > min(free, limits.budget, caps.get(cat, free)) or offer["margin"] <= 0:
            continue
        # The lower bound penalises wide intervals. Carrying cost is a hurdle,
        # not an actual charge. Allow 30 days when the median isn't identified.
        median_days = offer["forecast"]["median"]
        days = max(1, median_days) if median_days is not None else 30
        expected = round(point["probability"] * offer["margin"])
        hurdle = round(cost * cfg.hurdle_bps * min(days, 30) / 300000)
        conservative = offer["margin"] * (point["low"] + point["probability"]) / 2
        score = (
            conservative * (1 + 7 / (7 + days)) * (1 - offer["risk_penalty"]) - hurdle
        )
        if score <= 0:
            continue
        options.append(
            {
                "id": offer["id"],
                "title": offer["title"],
                "category": cat,
                "cost": cost,
                "probability": point,
                "curve": offer["forecast"]["horizons"],
                "days": offer["forecast"]["median"],
                "expected": expected,
                "margin": offer["margin"],
                "hurdle": hurdle,
                "utility": round(score, 2),
                "risk_penalty": offer["risk_penalty"],
                "factors": offer.get("factors", []),
                "daily": round(expected / days, 2),
            }
        )
    options.sort(key=lambda i: (-i["utility"] / i["cost"], i["id"]))
    # Keep both high-scoring and low-spend alternatives as the frontier grows.
    states = [(0, 0, {}, ())]
    approximate = False
    for index, opt in enumerate(options):
        cat = opt["category"]
        cap = caps.get(cat, free)
        extra = []
        for score, cost, exposure, chosen in states:
            paid = exposure.get(cat, 0)
            if cost + opt["cost"] > free or paid + opt["cost"] > cap:
                continue
            utility = opt["utility"] * (0.90 if paid else 1)
            extra.append(
                (
                    score + utility,
                    cost + opt["cost"],
                    exposure | {cat: paid + opt["cost"]},
                    (*chosen, index),
                )
            )
        states.extend(extra)
        if len(states) > 512:
            approximate = True
            states.sort(key=lambda x: (-x[0], x[1]))
            states = (
                states[:384] + sorted(states[384:], key=lambda x: (x[1], -x[0]))[:128]
            )
    best = max(states, key=lambda x: (x[0], -x[1]))
    basket = [options[i] for i in best[3]]
    single = max(options, key=lambda x: x["utility"], default=None)
    recovery_curve = {}
    if basket:
        for day in ("1", "3", "7", "14", "30"):
            # Do not silently drop units with an unidentified probability.
            if all(x["curve"][day] for x in basket):
                recovery_curve[day] = {
                    bound: sum(
                        round(x["cost"] * x["curve"][day][bound]) for x in basket
                    )
                    for bound in ("probability", "low", "high")
                }
            else:
                recovery_curve[day] = None
    return {
        "recovery_curve": recovery_curve,
        "available": free,
        "evaluated": len(candidates),
        "unsupported": unsupported,
        "approximate": approximate,
        "cost": best[1],
        "remaining": free - best[1],
        "picks": basket,
        "expected": sum(x["expected"] for x in basket),
        "recovery": sum(
            round(x["cost"] * x["probability"]["probability"]) for x in basket
        ),
        "utility": round(best[0], 2),
        "best_single": single,
    }

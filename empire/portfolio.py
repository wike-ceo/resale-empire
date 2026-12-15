"""Simulate one purchase per distinct unit, never write ledger entries."""

from collections import defaultdict
from math import ceil
from statistics import correlation, median

from .market import normalize, scope


def correlations(sales, now):
    """Same provenance only. Weekly returns need two adjacent, supported weeks."""
    weeks = defaultdict(list)
    for identity, rows in sales.items():
        for sale in rows:
            if sale.verified and sale.sold_at and sale.sold_at <= now:
                week = int((now - sale.sold_at).total_seconds() // 604800)
                if week < 53:
                    weeks[identity, week].append(sale.amount)
    medians = {k: median(v) for k, v in weeks.items() if len(v) >= 3}
    changes = defaultdict(dict)
    for (product, week), price in medians.items():
        previous = medians.get((product, week + 1))
        if previous:
            changes[product][week] = price / previous - 1
    return changes


def association(changes, a, b):
    if not changes or a not in changes or b not in changes or a[0] != b[0]:
        return None
    x, y = changes[a], changes[b]
    common = sorted(x.keys() & y.keys())
    n = len(common)
    if n < 8 or any(len({s[k] for k in common}) < 2 for s in (x, y)):
        return None
    rho = correlation([x[k] for k in common], [y[k] for k in common])
    return {"weeks": n, "r": round(rho * n / (n + 8), 4)}


def allocate(candidates, cash, cfg, *, exact=False, changes=None):
    """Bounded beam over 0/1 portfolios. All inputs are in cents."""
    if exact and len(candidates) > 15:
        raise ValueError("Máximo de 15 candidatos en enumeración exacta")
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
        holding = cfg.holding_daily * ceil(min(30, days))
        expected = round(point["probability"] * offer["margin"]) - holding
        stress = (
            offer["margin"]
            - holding
            - round((offer["margin"] + cost) * cfg.stress_percent / 100)
        )
        risk = ceil(cost * offer["risk_penalty"])
        cap = offer.get("exposure", {})
        max_category = min(
            caps.get(cat, free),
            limits.category_limit - cap.get("category", 0)
            if limits.category_limit is not None
            else free,
        )
        max_product = (
            limits.product_limit - cap.get("product", 0)
            if limits.product_limit is not None
            else free
        )
        if cost > min(max_category, max_product) or (
            cfg.risk_budget is not None and risk > cfg.risk_budget
        ):
            continue
        hurdle = round(cost * cfg.hurdle_bps * min(days, 30) / 300000)
        conservative = offer["margin"] * (point["low"] + point["probability"]) / 2
        score = (
            conservative * (1 + 7 / (7 + days)) * (1 - offer["risk_penalty"])
            - hurdle
            - holding
        )
        if score <= 0 or expected <= 0:
            continue
        options.append(
            {
                "id": offer["id"],
                "title": offer["title"],
                "category": cat,
                "cost": cost,
                "product": offer.get("product", (offer["id"],)),
                "category_room": max_category,
                "product_room": max_product,
                "holding": holding,
                "risk_amount": risk,
                "stress": stress,
                "expected_roi": round(100 * expected / cost, 2),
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
    pairs = {}

    def link(a, b):
        key = tuple(sorted((a, b)))
        if key not in pairs:
            pairs[key] = association(changes, *key)
        return pairs[key]

    for index, opt in enumerate(options):
        cat = opt["category"]
        product = opt["product"]
        extra = []
        for score, cost, exposure, chosen in states:
            paid = exposure.get(cat, 0)
            reserved = exposure.get(product, 0) + opt["cost"]
            risk = exposure.get(None, 0) + opt["risk_amount"]
            if (
                cost + opt["cost"] > free
                or paid + opt["cost"] > opt["category_room"]
                or reserved > opt["product_room"]
                or (cfg.risk_budget is not None and risk > cfg.risk_budget)
            ):
                continue
            corr = 0
            if changes and product in changes:
                for other in exposure:
                    if isinstance(other, tuple) and other in changes:
                        pair = link(product, other)
                        if pair:
                            corr = max(corr, pair["r"])
            utility = opt["utility"] * (0.90 if paid else 1) * (1 - 0.2 * corr)
            extra.append(
                (
                    score + utility,
                    cost + opt["cost"],
                    exposure | {cat: paid + opt["cost"], product: reserved, None: risk},
                    (*chosen, index),
                )
            )
        states.extend(extra)
        if not exact and len(states) > 512:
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
    links = []
    products = [p for p in best[2] if isinstance(p, tuple) and changes and p in changes]
    for i, prod in enumerate(products):
        for other in products[: i + 1]:
            if prod == other and sum(x["product"] == prod for x in basket) < 2:
                continue
            if (pair := link(prod, other)) and len(links) < 20:
                links.append(pair | {"a": prod, "b": other})
    return {
        "risk_amount": best[2].get(None, 0),
        "holding": sum(x["holding"] for x in basket),
        "stress": sum(x["stress"] for x in basket),
        "stress_percent": cfg.stress_percent,
        "correlations": links,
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

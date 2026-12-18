"""Descriptive statistics on a local sample, conditional pricing and decision support."""

import json
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import UTC, datetime
from math import ceil
from statistics import median

from .capital import concentration_hhi
from .cohorts import age_days, cohorts
from .domain import Evidence, State
from .market import deductions
from .portfolio import allocate, correlations
from .survival import conditional, estimate

WINDOWS = (7, 14, 30, 60, 90)


def seasonality(dated, now):
    # Compare complete calendar years only, with observations in every month.
    years = defaultdict(Counter)
    for sale in dated:
        date = sale.sold_at.astimezone(UTC)
        if date.year < now.year:
            years[date.year][date.month] += 1
    complete = [counts for counts in years.values() if len(counts) == 12]
    if len(complete) < 2:
        return None
    return [
        round(sum(c[m] * 12 / c.total() for c in complete) / len(complete), 2)
        for m in range(1, 13)
    ]


def describe(sales, offers, now):
    dated = [s for s in sales if s.verified and s.sold_at and s.sold_at <= now]
    ages = [((now - s.sold_at).total_seconds() / 86400, s.amount) for s in dated]
    windows = {
        str(d): sum(age <= d for age, _ in ages) if dated else None for d in WINDOWS
    }
    n = len(offers)
    sellers = Counter((i.platform, i.seller_ref) for i in offers if i.seller_ref)
    hhi = (
        round(sum((v / n) ** 2 for v in sellers.values()), 3)
        if n >= 3 and sellers.total() == n
        else None
    )
    prices = [p for age, p in ages if age <= 90]
    history = []
    for block in reversed(range(6)):
        group = [
            p
            for age, p in ages
            if block * 15 < age <= (block + 1) * 15 or block == 0 and age == 0
        ]
        history.append(
            {
                "days_ago": block * 15,
                "count": len(group) if dated else None,
                "median": median(group) if group else None,
            }
        )
    sold = windows["30"]
    recent = windows["7"]
    prior = windows["14"] - recent if dated else None
    return {
        "sales": windows,
        "supply": n,
        "provenance": {
            "ratios": "derivados de la muestra",
            "forecast": "estimado",
            "missing": "desconocido",
        },
        "dated": len(dated),
        "undated": sum(1 for s in sales if s.verified and s.sold_at is None),
        "excluded_future": sum(1 for s in sales if s.sold_at and s.sold_at > now),
        "turnover": round(sold / (sold + n), 4) if dated and sold + n else None,
        "demand_supply": round(sold / n, 3) if dated and n else None,
        "saturation": round(n / sold, 2) if sold else None,
        "seller_hhi": hhi,
        "known_sellers": sellers.total(),
        "emerging": recent >= prior * 1.5 if dated and prior >= 3 else None,
        "seasonality": seasonality(dated, now),
        "price_history": history,
        "median_90": median(prices) if prices else None,
    }


def strategies(prices, offers, follow):
    if len(prices) < 3:
        return []
    out = []
    for label, q in (("Rápida", 0.25), ("Equilibrada", 0.5), ("Mayor margen", 0.75)):
        index = (len(prices) - 1) * q
        target = prices[ceil(index) if q > 0.5 else int(index)]
        similar = [r for r in follow if abs(r.asking - target) * 10 <= target]
        model = estimate(similar)
        below = bisect_left(offers, target)
        risks = []
        if model["median"] is None:
            risks.append("Plazo sin evidencia suficiente")
        if prices[-1] > prices[0] * 2:
            risks.append("Precios dispersos")
        out.append(
            {
                "strategy": label,
                "price": target,
                "days": model["median"],
                "units": model["units"],
                "below": below,
                "risk": risks,
                "confidence": "limitada" if risks or len(prices) < 12 else "moderada",
            }
        )
    return out


def net_scenarios(scenarios, v, cfg, own_ask):
    if v["price_status"] != "confirmado":
        return []
    result = []
    for s in scenarios:
        charges = deductions(s["price"], cfg)
        profit = s["price"] - charges - v["cost"]
        below = s["below"] - int(own_ask is not None and own_ask < s["price"])
        risk = s["risk"] + v["risk"] + (["Margen no positivo"] if profit <= 0 else [])
        if below:
            risk.append(f"{below} ofertas más baratas")
        result.append(
            s
            | {
                "risk": risk,
                "below": below,
                "confidence": "limitada" if risk else s["confidence"],
                "deductions": charges,
                "profit": profit,
                "roi": round(profit * 100 / v["cost"], 2),
            }
        )
    return result


def analyze(
    db, items, values, cfg, cash, selected, *, benchmark=False, rows_only=False
):
    now = datetime.now(UTC)
    samples = cohorts(db, now.timestamp())
    sales = defaultdict(list)
    for product, body in db.execute("SELECT product,body FROM sales"):
        sales[tuple(json.loads(product))].append(Evidence.model_validate_json(body))
    groups = defaultdict(list)
    for k, v in values.items():
        groups[v["identity"]].append(k)
    ranking = []
    changes = []
    categories = defaultdict(list)
    outlook = []
    candidates = defaultdict(list)
    for identity, keys in groups.items():
        if rows_only and selected.isdisjoint(keys):
            continue
        origin, category, *name = identity
        active = [
            items[k]
            for k in keys
            if items[k].state == State.AVAILABLE and not values[k]["duplicate"]
        ]
        asking = sorted(
            i.price
            for i in active
            if values[i.external_id]["price_status"] == "confirmado"
        )
        history = sales[identity]
        data = describe(history, active, now)
        data["origin"] = origin
        data["confirmed_offers"] = len(asking)
        data["price_quality"] = round(len(asking) / len(active), 3) if active else None
        model = estimate(samples[identity])
        prices = sorted(
            s.amount
            for s in history
            if s.verified
            and (
                (s.sold_at and 0 <= (now - s.sold_at).total_seconds() <= 90 * 86400)
                or (origin == "sintético" and not s.sold_at)
            )
        )
        scenarios = (
            strategies(prices, asking, samples[identity])
            if selected.intersection(keys)
            else []
        )
        if selected.intersection(keys):
            data["supply_history"] = [
                dict(r)
                for r in db.execute(
                    "SELECT day,active FROM daily_supply WHERE product=? ORDER BY day DESC LIMIT 10",
                    (json.dumps(identity),),
                )
            ][::-1]
        label = " ".join(x for x in name if x)
        point = model["horizons"]["30"]
        if active:
            outlook.append(
                {
                    "id": active[0].external_id,
                    "name": label or active[0].title,
                    "category": category,
                    "origin": origin,
                    "sales": data["sales"]["30"],
                    "turnover": data["turnover"],
                    "saturation": data["saturation"],
                    "supply": len(active),
                    "units": model["units"],
                    "horizons": model["horizons"],
                    "ask": [asking[0], asking[len(asking) // 2], asking[-1]]
                    if asking
                    else [],
                }
            )
        if active and point:
            ranking.append(
                {
                    "name": label,
                    "category": category,
                    "origin": origin,
                    "p30": point,
                    "days": model["median"],
                    "units": model["units"],
                }
            )
        if data["emerging"] or values[keys[0]]["trend"] is not None:
            changes.append(
                {
                    "name": label,
                    "origin": origin,
                    "emerging": data["emerging"],
                    "price_change": values[keys[0]]["trend"],
                    "sales": data["sales"],
                }
            )
        for key in keys:
            v = values[key]
            item = items[key]
            if key in selected:
                age = (item.updated - item.created).total_seconds() / 86400
                v["demand"] = data | {
                    "favorites_per_day": round(item.favorites / age, 2)
                    if item.favorites is not None and age >= 1
                    else None
                }
                v["forecast"] = model
                landmark = (
                    age_days(db, item, identity, now.timestamp())
                    if item.state == State.AVAILABLE
                    else None
                )
                if landmark is not None:
                    residual = conditional(samples[identity], landmark)
                    v["conditional"] = {
                        "age": round(landmark, 3),
                        "units": residual["units"],
                        "p7": residual["horizons"]["7"],
                    }
                v["strategies"] = net_scenarios(
                    scenarios,
                    v,
                    cfg,
                    item.price
                    if item.state == State.AVAILABLE and not v["duplicate"]
                    else None,
                )
            if not rows_only and v["opportunity"]:
                categories[origin, category].append(v["margin"])
                factors = [
                    f"Estabilidad {v['stability']}/100",
                    f"{v['comparable_count']} ventas comparables en la muestra",
                    f"{model['censored']} censuras",
                    f"Modelo v{v['model']}, capital en categoría {v['exposure']['category'] / 100:.2f} €",
                    "Prioridad por utilidad ajustada por euro, liquidez y riesgo",
                ]
                if item.feed == "browse":
                    factors.append("Cobertura de búsqueda limitada")
                factors.extend(v["hints"])
                candidates[origin].append(
                    {
                        "id": key,
                        "title": item.title,
                        "category": category,
                        "cost": v["cost"],
                        "margin": min(v["personal_margin"], v["margin"]),
                        "product": identity,
                        "exposure": v["exposure"],
                        "forecast": model,
                        "factors": factors,
                        "risk_penalty": min(
                            0.5,
                            (100 - (v["stability"] or 0)) / 200
                            + (0.1 if item.feed == "browse" else 0)
                            + (0.1 if v["hints"] else 0),
                        ),
                    }
                )
    if rows_only:
        return {}
    sectors = [
        {"origin": o, "category": c, "count": len(m), "median": median(m)}
        for (o, c), m in categories.items()
    ]
    returns = correlations(sales, now)
    portfolios = {}
    for origin, options in candidates.items():
        small = len(options) <= 15
        best = allocate(options, cash, cfg, exact=small, changes=returns)
        best.update(
            concentration_hhi=concentration_hhi(best["picks"]),
            worst_single_loss=-max((p["cost"] for p in best["picks"]), default=0),
            cash_alternative_profit=0,
            guaranteed_growth=False,
        )
        portfolios[origin] = best
        if benchmark and small:
            bounded = allocate(options, cash, cfg, changes=returns)
            best["exact_utility"] = best["utility"]
            best["gap"] = round(best["utility"] - bounded["utility"], 2)
    return {
        "as_of": now.isoformat(),
        "coverage": "Muestra local parcial",
        "outlook": sorted(outlook, key=lambda r: r["sales"] or 0, reverse=True)[:30],
        "rank": sorted(ranking, key=lambda x: x["p30"]["low"], reverse=True)[:12],
        "categories": sorted(sectors, key=lambda x: x["median"], reverse=True)[:12],
        "trends": sorted(changes, key=lambda x: x["emerging"] is True, reverse=True)[
            :12
        ],
        "portfolios": portfolios,
    }

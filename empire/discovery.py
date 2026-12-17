"""Plan bounded searches from locally measured markets. No invented outcomes."""

import hashlib
import json
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from .domain import Search, State
from .finance import limits
from .market import normalize, scope

SEEDS = (
    "consolas",
    "herramientas",
    "LEGO",
    "videojuegos",
    "móviles",
    "electrónica",
    "electrodomésticos",
    "muebles",
    "coleccionismo",
    "fotografía",
    "instrumentos musicales",
    "deporte",
)


def key(search):
    return ("wp:" if search.platform == "wallapop" else "") + hashlib.sha256(
        json.dumps(
            [
                search.platform,
                normalize(search.term),
                normalize(search.category),
                search.category_id,
            ]
        ).encode()
    ).hexdigest()[:20]


def matches(search, item):
    return (
        search.platform in ("all", item.platform)
        and (not search.category_id or search.category_id in item.category_ids)
        and (
            not search.category
            or normalize(search.category) == normalize(item.category)
        )
        and normalize(search.query) in normalize(item.title + " " + item.description)
    )


def candidates(items, values, cfg, cash, db=None):
    if not cfg.discovery:
        return []
    groups = defaultdict(list)
    for k, item in items.items():
        if item.state == State.AVAILABLE and not values[k].get("duplicate"):
            groups[values[k]["identity"]].append(k)
    output = []
    for keys in groups.values():
        winner = max(keys, key=lambda k: values[k]["score"])
        item = items[winner]
        v = values[winner]
        demand = v["comparable_count"]
        cap = limits(scope(cfg, item.category), cash)
        liquid = v["components"]["turnover"]
        stable = v["stability"] or 0
        feasible = v["cost"] <= cap["spendable"] and item.price <= cap["maximum"]
        score = round(
            min(1, demand / 5) * 20
            + min(1, demand / len(keys)) * 15
            + v["components"]["margin"] * 0.2
            + liquid * 0.15
            + stable * 0.1
            + (10 if not v["risk"] else 0)
            + (10 if feasible else 0)
        )
        proven = bool(
            demand >= 3
            and v["confidence"] != "baja"
            and v["opportunity"]
            and score >= 60
        )
        local = v["analysis"]
        name = (
            " ".join(
                local[k] for k in ("brand", "model", "version", "variant") if local[k]
            )
            if local["model"]
            else ""
        )
        if v["inferred"]:
            _, _, brand, model, variant = v["identity"]
            name = " ".join(x for x in (brand, model, variant.partition(" | ")[0]) if x)
        term = name[:80]
        if not normalize(term or item.category) or v["risk"]:
            continue
        search = Search(query=term, category=item.category, experimental=not proven)
        output.append(
            {
                "search": search.model_dump(),
                "origin": item.origin,
                "score": score,
                "sales": demand,
                "active": len(keys),
                "stability": v["stability"],
                "liquidity": liquid,
                "affordable": feasible,
                "margin": v["margin"],
                "risk": len(v["risk"]),
            }
        )
    if db is not None:
        coverage = {
            (r[0], "sandbox" if "sandbox.ebay.com" in r[3] else "observado"): min(
                1, r[1] / r[2]
            )
            for r in db.execute(
                "SELECT query,json_array_length(seen),total,signature FROM browse_progress WHERE total>0"
            )
        }
        output.extend(historical(db, groups))
        cutoff = (datetime.now(UTC) - timedelta(days=90)).isoformat()
        frequency = {
            (o, c): n
            for o, c, n in db.execute(
                "SELECT origin,category,count(distinct item) FROM predictions WHERE stamp>=? GROUP BY origin,category",
                (cutoff,),
            )
        }
        personal = {
            c: (n, profit, cost)
            for c, n, profit, cost in db.execute("""SELECT json_extract(identity,'$[1]'),count(*),sum(proceeds-cost),sum(cost)
          FROM inventory JOIN purchases USING(item) WHERE origin='observado' AND prediction IS NOT NULL AND sold IS NOT NULL GROUP BY 1""")
        }
        for candidate in output:
            cat = normalize(candidate["search"]["category"])
            origin = candidate["origin"]
            n, profit, cost = (
                personal.get(cat, (0, 0, 0)) if origin == "observado" else (0, 0, 0)
            )
            hits = frequency.get((origin, cat), 0)
            evidence = min(1, candidate["sales"] / 12)
            adjustment = min(1, max(-1, profit / cost)) * n / (n + 12) if cost else 0
            fraction = (
                coverage.get((key(Search(**candidate["search"])), origin))
                if origin != "sintético"
                else None
            )
            if fraction is not None:
                evidence *= fraction
            candidate.update(
                sample_fraction=fraction,
                frequency=hits,
                personal=n,
                personal_roi=round(100 * profit / cost, 1) if cost else None,
                coverage="muestra local parcial",
                quality=round(100 * evidence),
            )
            candidate["score"] = max(
                0,
                min(
                    100,
                    round(
                        candidate["score"] * 0.90
                        + min(5, hits)
                        + 5 * evidence
                        + 10 * adjustment
                    ),
                ),
            )
    output.sort(
        key=lambda c: (not c["search"]["experimental"], c["score"]), reverse=True
    )
    distinct = {}
    for candidate in output:
        distinct.setdefault(
            (candidate["origin"], key(Search(**candidate["search"]))), candidate
        )
    # Give each market a first slot before adding more variants.
    buckets = defaultdict(list)
    for candidate in distinct.values():
        buckets[candidate["origin"], normalize(candidate["search"]["category"])].append(
            candidate
        )
    out = []
    while len(out) < cfg.candidates and buckets:
        for cat in list(buckets):
            out.append(buckets[cat].pop(0))
            if not buckets[cat]:
                del buckets[cat]
            if len(out) == cfg.candidates:
                break
    return out


def plan(cfg, discovered, mode, platform="ebay"):
    searches = list(cfg.searches)
    if cfg.discovery:
        for c in discovered:
            if c["origin"] == ("sandbox" if mode == "sandbox" else "observado"):
                searches.append(Search(**c["search"]))
        if cfg.exploration:
            searches.extend(Search(category=seed, experimental=True) for seed in SEEDS)
    unique = {}
    for search in searches:
        if search.platform in ("all", platform):
            if platform == "wallapop":
                search = search.model_copy(update={"platform": platform})
            unique.setdefault(
                (
                    normalize(search.term),
                    normalize(search.category),
                    search.category_id,
                ),
                search,
            )
    return list(unique.values())


def select(searches, last, now, tick, share, bonuses=None, recent=()):
    # Allocate fractional slots over time, lend idle slots when a pool is empty.
    experiment = (tick + 1) * share // 100 > tick * share // 100
    due = [
        s
        for s in searches
        if now - last.get(key(s), 0) >= s.interval and (not s.experimental or share > 0)
    ]
    if not due:
        return None

    def sector(s):
        return normalize(s.category) or s.category_id or normalize(s.term)

    sectors = {key(s): sector(s) for s in searches}
    if (
        len(recent) == 2
        and sectors.get(recent[0])
        and sectors.get(recent[0]) == sectors.get(recent[1])
    ):
        alternatives = [
            s
            for s in due
            if sector(s) != sectors[recent[0]] and s.experimental == experiment
        ]
        if alternatives:
            due = alternatives

    def rank(s):
        k = key(s)
        wait = (now - last[k]) / s.interval if k in last else 4
        return (
            s.experimental != experiment,
            -(wait + (bonuses or {}).get(k, 0)),
            last.get(k, 0),
        )

    return min(due, key=rank)


def rich_alert(item, value):
    age = max(0, int((datetime.now(UTC) - item.created).total_seconds() // 60))
    priority = (
        "alta"
        if value["score"] >= 80 and age <= 120
        else "media"
        if value["score"] >= 65
        else "normal"
    )
    reasons = [
        f"{value['comparable_count']} ventas comparables frente a {value['supply']} ofertas",
        "Precio confirmado y coste dentro del capital libre",
        "Margen y rentabilidad superiores o iguales a los mínimos",
    ]
    if "exposure" in value:
        reasons.extend(
            [
                value["priority_reason"],
                "Muestra parcial, venta incierta. Verifica los límites de inventario en el panel.",
            ]
        )
    return {
        "platform": item.platform,
        "photo": item.image_url,
        "age_minutes": age,
        "roi": value["roi"],
        "days": value["days_mean"],
        "risk": value["risk"],
        "confidence": value["confidence"],
        "priority": priority,
        "reasons": reasons,
        "product": item.title,
    }


def crosspost(item):
    """Only operator-provided unit IDs or strong cross-platform matches."""
    if item.shared_ref:
        fields = [item.origin, "reference", item.shared_ref]
    elif item.image_url and len(item.description) >= 40:
        fields = [
            item.origin,
            item.image_url,
            normalize(item.title),
            normalize(item.description),
        ]
    else:
        return None
    return hashlib.sha256(json.dumps(fields).encode()).hexdigest()


def velocity(db, item):
    points = db.execute(
        """SELECT observed,favorites FROM observations WHERE id=? AND present=1
                  AND favorites IS NOT NULL ORDER BY observed DESC LIMIT 1000""",
        (item.external_id,),
    ).fetchall()
    if len(points) < 3 or item.favorites is None:
        return None
    duration = (
        datetime.fromisoformat(points[0][0]) - datetime.fromisoformat(points[-1][0])
    ).total_seconds()
    if duration < 3600 or len({p[0] for p in points}) < 3:
        return None
    return round(86400 * (points[0][1] - points[-1][1]) / duration, 2)


def watchlist(cfg, generated):
    searches = {key(s): s for s in cfg.searches}
    for row in generated:
        query = Search(**row["search"])
        if cfg.exploration or not query.experimental:
            searches.setdefault(key(query), query)
    return searches


def track(db, cfg, items, values, cash):
    generated = candidates(items, values, cfg, cash, db)
    previous = dict(db.execute("SELECT id,stamp FROM watch_state"))
    now = datetime.now(UTC)
    for identity, query in watchlist(cfg, generated).items():
        if (
            identity in previous
            and (now - datetime.fromisoformat(previous[identity])).total_seconds()
            < query.interval
        ):
            continue
        hits = [
            k
            for k, i in items.items()
            if matches(query, i)
            and i.state == State.AVAILABLE
            and not values[k]["duplicate"]
        ]
        db.execute(
            """INSERT INTO watch_state(id,stamp,matches,runs) VALUES(?,?,?,1)
                      ON CONFLICT(id) DO UPDATE SET stamp=excluded.stamp,matches=excluded.matches,runs=runs+1""",
            (identity, now.isoformat(), len(hits)),
        )


def historical(db, occupied):
    """Cold start from verified sales without assuming present supply, price or profit."""

    from .domain import Evidence

    cutoff = datetime.now(UTC) - timedelta(days=90)
    groups = defaultdict(list)
    for identity, body in db.execute(
        "SELECT product,body FROM sales WHERE origin='observado'"
    ):
        identity = tuple(json.loads(identity))
        if identity in occupied:
            continue
        sale = Evidence.model_validate_json(body)
        if (
            sale.verified
            and sale.sold_at
            and cutoff <= sale.sold_at <= datetime.now(UTC)
        ):
            groups[identity].append(sale)
    for (_, category, brand, model, variant), sales in groups.items():
        name = " ".join(x for x in (brand, model, variant.partition(" | ")[0]) if x)[
            :80
        ]
        if len(sales) < 3 or not name or not category:
            continue
        amounts = [s.amount for s in sales]
        days = [s.days for s in sales if s.days is not None]
        liquidity = max(0, 100 - 2 * sum(days) // len(days)) if len(days) >= 3 else 0
        stability = round(100 * min(amounts) / max(amounts))
        query = Search(category=category[:80], query=name, experimental=True)
        yield {
            "search": query.model_dump(),
            "origin": "observado",
            "score": round(
                min(1, len(sales) / 5) * 20 + stability * 0.1 + liquidity * 0.15
            ),
            "sales": len(sales),
            "active": None,
            "stability": stability,
            "liquidity": liquidity,
            "affordable": None,
            "margin": None,
            "risk": None,
        }


def classify_markets(
    items: dict,
    values: dict,
    db=None,
) -> list[dict]:
    """Classify all observed categories (open-ended, never a closed list) by commercial evidence."""
    by_cat: dict[tuple, list[tuple]] = defaultdict(list)
    for k, item in items.items():
        if (
            item.state == State.AVAILABLE
            and k in values
            and not values[k].get("duplicate")
        ):
            cat = normalize(item.category) or "sin_categoria"
            by_cat[item.origin, cat].append((item, values[k]))

    personal_stats = defaultdict(lambda: {"trades": 0, "profit": 0})
    if db is not None:
        from .calibration import linked

        for row in linked(db, closed=True):
            stats = personal_stats[normalize(row["identity"][1])]
            stats["trades"] += 1
            stats["profit"] += row["profit"]
    ranked = []
    for (origin, cat), entries in by_cat.items():
        by_product = {}
        for i, v in entries:
            product_key = tuple(v.get("identity") or (i.external_id,))
            by_product[product_key] = max(
                by_product.get(product_key, 0), v.get("comparable_count", 0)
            )
        demand = sum(by_product.values())
        opps = sum(1 for _, v in entries if v.get("opportunity"))
        margins = [v["margin"] for _, v in entries if v.get("margin") is not None]
        avg_margin = round(sum(margins) / len(margins)) if margins else None
        avg_cost = round(sum(v.get("cost", 0) for _, v in entries) / len(entries))
        turnovers = [
            v["components"]["turnover"] for _, v in entries if "components" in v
        ]
        avg_turnover = round(sum(turnovers) / len(turnovers), 1) if turnovers else 0.0
        stabs = [v["stability"] for _, v in entries if v.get("stability") is not None]
        avg_stab = round(sum(stabs) / len(stabs), 1) if stabs else None
        risk_count = sum(1 for _, v in entries if v.get("risk"))
        risk_ratio = round(risk_count / len(entries), 3)
        verified_ratio = round(
            sum(1 for it, _ in entries if it.origin == "observado") / len(entries), 3
        )
        p_stat = personal_stats[cat] if origin == "observado" else None

        score = round(
            min(1.0, demand / 10) * 20
            + min(1.0, opps / max(1, len(entries))) * 20
            + min(1.0, max(0, avg_margin or 0) / 10_000) * 20
            + min(1.0, avg_turnover / 100) * 15
            + (1.0 - risk_ratio) * 15
            + verified_ratio * 10,
            2,
        )
        ranked.append(
            {
                "category": cat,
                "origin": origin,
                "observed_demand": demand if origin == "observado" else None,
                "comparables": demand,
                "active_competition": len(entries),
                "opportunity_frequency": round(opps / len(entries), 3),
                "opportunities": opps,
                "avg_net_margin": avg_margin,
                "avg_capital_required": avg_cost,
                "turnover": avg_turnover,
                "stability": avg_stab,
                "risk_ratio": risk_ratio,
                "data_quality_coverage": verified_ratio,
                "personal_performance": p_stat,
                "market_score": score,
                "status": "explotacion" if demand >= 3 and opps >= 1 else "exploracion",
            }
        )
    ranked.sort(key=lambda m: (-m["market_score"], m["category"]))
    return ranked


def balance_exploration(
    markets: list[dict],
    total_slots: int = 10,
    *,
    exploration_ratio: float = 0.25,
    max_category_share: float = 0.50,
    extra_categories: list[str] | None = None,
) -> dict:
    """Allocate monitoring capacity between known markets and new exploration without single-category lock-in."""
    total_slots = max(2, total_slots)
    exploration_ratio = max(0.0, min(0.8, exploration_ratio))
    max_per_cat = max(1, int(total_slots * max(0.1, min(0.8, max_category_share))))
    if total_slots >= 2 and max_per_cat >= total_slots:
        max_per_cat = total_slots - 1

    explore_slots = max(1, round(total_slots * exploration_ratio))
    exploit_slots = total_slots - explore_slots

    known = [m for m in markets if m.get("status") == "explotacion"]
    emerging = [m for m in markets if m.get("status") != "explotacion"]

    alloc: dict[str, int] = defaultdict(int)
    # Allocate exploitation slots respecting max_per_cat.
    remaining = exploit_slots
    idx = 0
    while remaining > 0 and known:
        cat = known[idx % len(known)]["category"]
        if alloc[cat] < max_per_cat:
            alloc[cat] += 1
            remaining -= 1
        idx += 1
        if idx > total_slots * 4:
            break

    # Allocate exploration slots across emerging + open-ended extra categories (never inventing sales).
    explore_pool = [m["category"] for m in emerging]
    for cat in extra_categories or []:
        norm = normalize(cat)
        if norm and norm not in explore_pool and norm not in alloc:
            explore_pool.append(norm)

    remaining += explore_slots
    idx = 0
    while remaining > 0 and explore_pool:
        cat = explore_pool[idx % len(explore_pool)]
        if alloc[cat] < max_per_cat:
            alloc[cat] += 1
            remaining -= 1
        idx += 1
        if idx > total_slots * 4:
            break

    return {
        "total_slots": total_slots,
        "exploration_ratio": exploration_ratio,
        "max_category_share": max_category_share,
        "allocation": dict(alloc),
        "single_category_dominated": any(v >= total_slots for v in alloc.values()),
    }

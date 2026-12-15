"""Group only matching identities and provenance. Sale IDs are platform-scoped."""

import json
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from math import ceil
from statistics import median

from . import discovery, intelligence
from .domain import Evidence, State
from .finance import balance
from .market import market_sample, normalize, product, valuation


def record_sales(db, items):
    for item in items:
        sales = list(item.sales)
        if item.sale_price is not None:
            elapsed = (
                ceil((item.sold_at - item.created).total_seconds() / 86400)
                if item.sold_at
                else None
            )
            sales.append(
                Evidence(
                    sale_id=item.external_id,
                    amount=item.sale_price,
                    verified=True,
                    sold_at=item.sold_at,
                    days=elapsed if elapsed is not None and elapsed <= 3650 else None,
                )
            )
        for sale in sales:
            if not sale.verified or (
                item.origin == "observado" and sale.sold_at is None
            ):
                continue
            record_sale(db, item, sale)


def record_sale(db, item, sale):
    key = json.dumps(product(item))
    params = (item.origin, item.platform, sale.sale_id)
    old = db.execute(
        "SELECT product,body FROM sales WHERE origin=? AND platform=? AND reference=?",
        params,
    ).fetchone()
    if old:
        prior = Evidence.model_validate_json(old[1])
        if (
            old[0] != key
            or prior.model_dump(exclude={"days"}) != sale.model_dump(exclude={"days"})
            or (
                prior.days is not None
                and sale.days is not None
                and prior.days != sale.days
            )
        ):
            raise ValueError("Venta contradictoria")
        if prior.days is None and sale.days is not None:
            db.execute(
                "UPDATE sales SET body=? WHERE origin=? AND platform=? AND reference=?",
                (sale.model_dump_json(), *params),
            )
        return
    db.execute(
        "INSERT INTO sales VALUES(?,?,?,?,?)", (*params, key, sale.model_dump_json())
    )


def identify(items, identities):
    """Match the whole normalized title only. Never infer a partial variant."""
    aliases = defaultdict(set)
    for identity in identities:
        origin, category, brand, model, variant = identity
        if brand and model:
            base, _, features = variant.partition(" | ")
            alias = " ".join(part for part in (brand, model, base) if part)
            aliases[origin, category, alias, features].add(identity)
    matched = {}
    for key, item in items.items():
        identity = product(item)
        if not item.model:
            options = aliases[
                item.origin,
                identity[1],
                normalize(item.title),
                identity[4].partition(" | ")[2],
            ]
            if len(options) == 1:
                choice = next(iter(options))
                if (not item.brand or identity[2] == choice[2]) and (
                    not item.variant or identity[4] == choice[4]
                ):
                    identity = choice
        matched[key] = identity
    return matched


def analyze(db, items, cfg, *, cash=None):
    """Build the product index once per snapshot instead of querying for each ad."""
    sales = defaultdict(list)
    for row in db.execute("SELECT product,body FROM sales"):
        sales[tuple(json.loads(row[0]))].append(Evidence.model_validate_json(row[1]))
    stock = {row[0] for row in db.execute("SELECT item FROM inventory")}
    identities = identify(
        items, set(sales) | {product(i) for i in items.values() if i.model}
    )
    primary = {}
    duplicates = {}
    for k, i in sorted(items.items(), key=lambda entry: (entry[1].price, entry[0])):
        ref = discovery.crosspost(i)
        if ref and i.state == State.AVAILABLE:
            first = primary.setdefault(ref, k)
            if first != k:
                duplicates[k] = first
    # Same seller, same detailed text but different IDs: review, never merge on title alone.
    similar = {}
    suspected = {}
    for k, i in items.items():
        if (
            i.seller_ref
            and i.state == State.AVAILABLE
            and len(normalize(i.description)) >= 25
        ):
            sig = (
                i.origin,
                i.platform,
                i.seller_ref,
                normalize(i.title),
                normalize(i.description),
            )
            other = similar.setdefault(sig, k)
            if other != k and k not in duplicates and other not in duplicates:
                suspected[k] = other
                suspected[other] = k
    owned = {discovery.crosspost(items[k]) for k in stock if k in items} - {None}
    supply = Counter(
        identities[k]
        for k, i in items.items()
        if i.state == State.AVAILABLE and k not in duplicates
    )
    cache = {}
    if cfg.ai != "rules":
        cache = {
            k: json.loads(body)
            for k, body in db.execute("SELECT digest,body FROM ai_cache")
        }
    cash = balance(db)["available"] if cash is None else cash
    values = {}
    samples = {}
    for key, item in items.items():
        identity = identities[key]
        inferred = identity != product(item)
        combined = item.model_copy(
            update={
                "sales": sales[identity],
                "model": identity[3] if inferred else item.model,
            }
        )
        group = (identity, item.updated if item.origin == "sintético" else None)
        if group not in samples:
            samples[group] = market_sample(combined)
        value = valuation(
            combined, cfg, cash, supply=supply[identity], sample=samples[group]
        )
        value["identity"] = identity
        value["inferred"] = inferred
        if item.feed == "browse" and datetime.now(UTC) - item.updated > timedelta(
            hours=24
        ):
            value["missing"].append("Sin confirmar en Browse durante 24 horas")
            value["opportunity"] = False
            value["confidence"] = "baja"
        value["owned"] = key in stock or discovery.crosspost(item) in owned
        value["duplicate"] = duplicates.get(key)
        if key in suspected:
            value["risk"].append(
                "posible duplicado del mismo vendedor: " + suspected[key]
            )
            value["confidence"] = "baja"
        value["analysis"] = intelligence.rules(item)
        value["suggestions"] = (
            cache.get(intelligence.fingerprint(item, cfg.ai_photos), {})
            if cache
            else {}
        )
        for field in ("defect", "counterfeit", "bait"):
            if field in value["suggestions"]:
                value["risk"].append("Revisar: " + value["suggestions"][field])
                value["confidence"] = "baja"
        if value["owned"] or value["duplicate"] or value["risk"]:
            value["opportunity"] = False
        values[key] = value
    from .commercial import annotate

    annotate(db, items, values, cfg, cash)
    return values


def overview(items, values):
    groups = defaultdict(list)
    for key in items:
        groups[values[key]["identity"]].append(key)
    catalog = []
    sectors = {}
    for identity, keys in groups.items():
        origin, category, brand, model, variant = identity
        active = [
            k
            for k in keys
            if items[k].state == State.AVAILABLE and not values[k]["duplicate"]
        ]
        prices = sorted(
            items[k].price for k in active if values[k]["price_status"] == "confirmado"
        )
        for k in active:
            price = items[k].price
            values[k]["cheaper"] = (
                bisect_left(prices, price)
                if values[k]["price_status"] == "confirmado"
                else None
            )
        favorites = sorted(
            items[k].favorites for k in active if items[k].favorites is not None
        )
        for k in active:
            count = items[k].favorites
            if count is not None and len(favorites) >= 3:
                values[k]["popularity"] = round(
                    100 * bisect_left(favorites, count) / (len(favorites) - 1)
                )
        demand = max(values[k]["comparable_count"] for k in keys)
        eligible = [k for k in active if values[k]["opportunity"]]
        potential = [
            k
            for k in active
            if values[k]["confidence"] != "baja" and (values[k]["margin"] or 0) > 0
        ]
        catalog.append(
            {
                "origin": origin,
                "category": category,
                "brand": brand,
                "model": model,
                "variant": variant,
                "supply": len(active),
                "sales": demand,
                "median_ask": median(prices) if prices else None,
                "favorites": sum(favorites) if favorites else None,
                "opportunities": len(eligible),
            }
        )
        sector = sectors.setdefault(
            (origin, category),
            {
                "category": category,
                "origin": origin,
                "supply": 0,
                "sales": 0,
                "opportunities": 0,
                "potential": 0,
                "best_margin": None,
            },
        )
        sector["supply"] += len(active)
        sector["sales"] += demand
        sector["opportunities"] += len(eligible)
        sector["potential"] += len(potential)
        for k in potential:
            sector["best_margin"] = max(sector["best_margin"] or 0, values[k]["margin"])
    return (
        sorted(
            catalog,
            key=lambda entry: (entry["opportunities"], entry["sales"]),
            reverse=True,
        ),
        sorted(
            sectors.values(),
            key=lambda entry: (entry["potential"], entry["sales"]),
            reverse=True,
        ),
    )

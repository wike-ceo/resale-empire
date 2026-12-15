"""Group only matching identities and provenance. Sale IDs are platform-scoped."""

import json
from bisect import bisect_left
from collections import Counter, defaultdict
from statistics import median

from .domain import Evidence, State
from .finance import balance
from .market import market_sample, normalize, product, valuation


def record_sales(db, items):
    for item in items:
        sales = list(item.sales)
        if item.sale_price is not None:
            sales.append(
                Evidence(
                    sale_id=item.external_id,
                    amount=item.sale_price,
                    verified=True,
                    sold_at=item.sold_at,
                    days=None,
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
        if old[0] != key or Evidence.model_validate_json(old[1]) != sale:
            raise ValueError("Venta contradictoria")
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
            alias = " ".join(part for part in (brand, model, variant) if part)
            aliases[origin, category, alias].add(identity)
    matched = {}
    for key, item in items.items():
        identity = product(item)
        if not item.model:
            options = aliases[item.origin, identity[1], normalize(item.title)]
            if len(options) == 1:
                choice = next(iter(options))
                if (not item.brand or identity[2] == choice[2]) and (
                    not item.variant or identity[4] == choice[4]
                ):
                    identity = choice
        matched[key] = identity
    return matched


def analyze(db, items, cfg):
    """Build the product index once per snapshot instead of querying for each ad."""
    sales = defaultdict(list)
    for row in db.execute("SELECT product,body FROM sales"):
        sales[tuple(json.loads(row[0]))].append(Evidence.model_validate_json(row[1]))
    stock = {row[0] for row in db.execute("SELECT item FROM inventory")}
    identities = identify(
        items, set(sales) | {product(i) for i in items.values() if i.model}
    )
    supply = Counter(
        identities[k] for k, i in items.items() if i.state == State.AVAILABLE
    )
    cash = balance(db)["available"]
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
        value["owned"] = key in stock
        if key in stock:
            value["opportunity"] = False
        values[key] = value
    return values


def overview(items, values):
    groups = defaultdict(list)
    for key in items:
        groups[values[key]["identity"]].append(key)
    catalog = []
    sectors = {}
    for identity, keys in groups.items():
        origin, category, brand, model, variant = identity
        active = [k for k in keys if items[k].state == State.AVAILABLE]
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

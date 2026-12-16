"""Conservative, explainable market heuristics. Never turn asking prices into sales."""

import re
import unicodedata
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from statistics import median

from .domain import Listing, Settings, State
from .finance import limits


@lru_cache(maxsize=4096)
def normalize(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text.casefold().replace("+", " plus "))
    folded = re.sub(r"(\d)\s+(gb|tb|mb|mm|cm)\b", r"\1\2", folded)
    ascii_folded = "".join(c for c in folded if not unicodedata.combining(c))
    return " ".join(re.findall(r"[^\W_]+", ascii_folded))


def scope(cfg, category):
    for name, rule in cfg.category_limits.items():
        if normalize(name) == normalize(category):
            return cfg.model_copy(
                update=rule.model_dump(exclude_none=True, exclude={"allocation"})
            )
    return cfg


def product(item):
    variant = normalize(item.variant or "")
    traits = (
        normalize(item.condition or ""),
        normalize(item.version or ""),
        normalize(item.warranty or ""),
        sorted(normalize(a) for a in item.accessories),
        sorted(normalize(d) for d in item.defects),
    )
    if any(traits):
        labels = ("estado", "versión", "garantía", "accesorios", "daños")
        variant += " | " + " · ".join(
            f"{label}: {', '.join(val) if isinstance(val, list) else val}"
            for label, val in zip(labels, traits, strict=True)
            if val
        )
    return (
        item.origin,
        normalize(item.category),
        normalize(item.brand or ""),
        normalize(item.model) if item.model else normalize(item.title),
        variant,
    )


def deductions(price, cfg):
    return (price * (cfg.commission_bps + cfg.depreciation_bps) + 9999) // 10000


def signals(item: Listing, usual: float | None):
    text = normalize(item.title + " " + item.description)
    category = normalize(item.category)
    hints = []
    flags = []
    for rule, reason in (
        (
            r"\b(rot[oa]s?|averiad[oa]|averia|no funciona|no enciende|para reparar|despiece|defectuos[oa])\b",
            "posible avería",
        ),
        (
            r"\b(replica|imitacion|fals[oa]|copia|no original|clon|fake)\b",
            "posible falsificación",
        ),
        (
            r"\b(pago por adelantado|solo bizum|fuera de la plataforma|pago anticipado)\b",
            "pago sospechoso",
        ),
    ):
        if re.search(rule, text):
            flags.append(reason)
    bait = re.search(
        r"\b(pregunta(?:r|me)? (?:el )?precio|consultar precio|precio (?:por |en )?privado|precio simbolico|precio ficticio|precio (?:por |la )?pieza|precio a convenir|no es el precio)\b",
        text,
    )
    negotiable = re.search(
        r"\b(escucho ofertas|hacer oferta|precio orientativo|desde [0-9]+)\b", text
    )
    symbolic = item.price in {1, 10, 99, 100, 111, 123, 11100, 12300, 12345, 123400}
    far = usual is not None and item.price * 5 < usual
    if symbolic:
        hints.append("importe simbólico recurrente")
    if far:
        hints.append("muy por debajo de ventas comparables")
    if (
        category in {"moviles", "consolas", "electronica", "informatica"}
        and item.price <= 100
    ):
        hints.append("importe atípico para la categoría")
    if re.search(r"\b(lote|pack|conjunto|varias unidades)\b", text) and re.search(
        r"\b(por unidad|cada un[oa]|unidad suelta|precio unitario)\b", text
    ):
        flags.append("lote con precio unitario")
        bait = re.search("lote|pack|conjunto|varias unidades", text)
    if re.search(
        r"\b(no probado|sin probar|estado desconocido|no se si funciona|leer bien|solo caja|solo embalaje)\b",
        text,
    ):
        flags.append("descripción ambigua o producto sin comprobar")
    if re.search(
        r"\b(pantalla partida|placa danada|para piezas|bloqueo icloud|bateria hinchada)\b",
        text,
    ):
        flags.append("daños o bloqueo declarado")
    if re.search(
        r"\b(imitacion|reproduccion|replica|autenticidad desconocida|estilo original|tipo original)\b",
        text,
    ):
        flags.append("autenticidad dudosa")
    declared = set(re.findall(r"\b\d+(?:gb|tb)\b", normalize(item.variant or "")))
    shown = set(re.findall(r"\b\d+(?:gb|tb)\b", normalize(item.title)))
    if declared and shown and declared.isdisjoint(shown):
        flags.append("capacidad del título incompatible con la variante")
    if usual and item.price > usual * 2:
        hints.append("precio superior al doble de la mediana verificada")
    if bait:
        hints.append(bait.group())
        status = "señuelo"
    elif negotiable:
        hints.append(negotiable.group())
        status = "sospechoso" if symbolic or far else "no confirmado"
    elif item.price_confirmed:
        status = "confirmado"
    elif symbolic or far:
        status = "sospechoso"
    else:
        status = "no confirmado"
    return status, hints, flags


def market_sample(item: Listing):
    now = datetime.now(UTC) if item.origin == "observado" else item.updated
    sales = [
        s
        for s in item.sales
        if s.verified
        and (
            (s.sold_at is None and item.origin == "sintético")
            or (s.sold_at is not None and now - timedelta(days=90) <= s.sold_at <= now)
        )
    ]
    prices = sorted(s.amount for s in sales)
    days = [s.days for s in sales if s.days is not None]
    typical = median(prices) if prices else None
    recent = [
        s.amount for s in sales if s.sold_at and s.sold_at >= now - timedelta(days=45)
    ]
    earlier = [
        s.amount for s in sales if s.sold_at and s.sold_at < now - timedelta(days=45)
    ]
    trend = (
        round(100 * (median(recent) / median(earlier) - 1), 1)
        if min(len(earlier), len(recent)) >= 3
        else None
    )
    return prices, days, typical, trend


def valuation(
    item: Listing, cfg: Settings, available: int, supply: int, *, sample=None
):
    cfg = scope(cfg, item.category)
    if item.delivery is not None:
        cfg = cfg.model_copy(update={"shipping": max(item.delivery, cfg.shipping)})
    prices, days, typical, trend = sample if sample is not None else market_sample(item)
    status, hints, risk = signals(item, typical)
    text = normalize(item.title + " " + item.description)
    if trend is not None and abs(trend) >= 30:
        risk.append("cambio brusco de la mediana de ventas (≥30 %)")
    if (
        len(prices) >= 5
        and typical
        and abs(item.price - typical)
        > max(0.50 * typical, 4 * median(abs(p - typical) for p in prices))
    ):
        hints.append("precio atípico frente a la dispersión de ventas")
    risk.extend(item.defects)
    risk.extend(w for w in cfg.risk_words if normalize(w) and normalize(w) in text)
    matches = (
        normalize(cfg.query) in text
        and (
            not cfg.categories
            or normalize(item.category) in {normalize(c) for c in cfg.categories}
        )
        and (not cfg.states or item.state in cfg.states)
        and cfg.minimum <= item.price <= cfg.maximum
    )
    window = limits(cfg, available)
    cost = item.price + window["fees"]
    in_range = matches and item.price <= window["maximum"]
    affordable = cost <= window["spendable"]
    estimate = prices[(len(prices) - 1) // 4] if prices else None
    margin = (
        estimate - deductions(estimate, cfg) - cost
        if estimate is not None and status == "confirmado"
        else None
    )
    missing = []
    if len(prices) < 3:
        missing.append("Menos de tres ventas comparables")
    elif prices[-1] > prices[0] * 2:
        missing.append("Precios dispersos")
    if len(days) < 3:
        missing.append("Rotación sin evidencia suficiente")
    elif sum(days) > 90 * len(days):
        missing.append("Rotación superior a 90 días")
    if len(prices) < supply:
        missing.append("Ventas insuficientes frente a la oferta")
    if status != "confirmado":
        missing.append("Precio pendiente de verificación")
    if item.origin == "observado" and not normalize(item.model or ""):
        missing.append("Modelo sin identificar")
    reliable = not missing and not risk
    duration = round(sum(days) / len(days), 1) if len(days) >= 3 else None
    liquidity = max(0, 100 - 2 * sum(days) // len(days)) if duration is not None else 0
    components = {
        "margin": max(0, min(100, (margin or 0) * 200 // cost)),
        "turnover": liquidity,
        "safety": 0 if risk or status != "confirmado" else 100,
        "capital": max(
            0, 100 - cost * 100 // max(1, min(cfg.budget, window["spendable"]))
        ),
        "quality": 100 if reliable else 0,
    }
    weights = cfg.weights.model_dump()
    score = sum(components[k] * w for k, w in weights.items()) // sum(weights.values())
    confidence = "baja"
    if reliable:
        confidence = "alta" if item.origin == "observado" else "simulada"
    return {
        "stability": round(100 * prices[0] / prices[-1]) if len(prices) >= 3 else None,
        "cost": cost,
        "estimate": estimate,
        "targets": [
            estimate,
            prices[(len(prices) - 1) // 2],
            prices[(3 * (len(prices) - 1) + 3) // 4],
        ]
        if prices
        else [],
        "deductions": deductions(estimate, cfg) if estimate is not None else None,
        "margin": margin,
        "typical": typical,
        "trend": trend,
        "roi": round(100 * margin / cost, 2) if margin is not None else None,
        "daily": round(margin / max(1, duration), 2)
        if duration is not None and margin is not None
        else None,
        "roi_daily": round(100 * margin / cost / max(1, duration), 2)
        if duration is not None and margin is not None
        else None,
        "matches": matches,
        "risk": risk,
        "missing": missing,
        "score": score,
        "price_status": status,
        "hints": hints,
        "components": components,
        "supply": supply,
        "comparable_count": len(prices),
        "days_mean": duration,
        "confidence": confidence,
        "in_range": in_range,
        "affordable": affordable,
        "opportunity": bool(
            in_range
            and affordable
            and reliable
            and item.state == State.AVAILABLE
            and margin is not None
            and margin > 0
            and margin >= cfg.min_profit
            and margin * 10000 >= cfg.min_roi_bps * cost
            and score >= cfg.min_score
        ),
    }


def brief(item, v):
    """Describe existing evidence. No new score or forecast."""
    checks = [
        (
            ("movil", "telefon", "smartphone"),
            "Comprueba batería, bloqueo de cuenta y capacidad.",
        ),
        (
            ("informat", "ordenador", "grafica", "portatil"),
            "Verifica el modelo exacto y pide una prueba de funcionamiento con carga.",
        ),
        (("videojuego", "juegos"), "Comprueba plataforma, región y formato físico."),
        (("consol",), "Verifica versión, mandos y lectura de juegos."),
        (("herramient",), "Comprueba desgaste, batería y cargador."),
        (
            ("electrodom",),
            "Pide una prueba completa y confirma el coste del transporte.",
        ),
        (
            ("mueble", "mobiliario"),
            "Mide el producto y confirma el coste de recogida y transporte.",
        ),
        (("deport",), "Verifica talla, desgaste y seguridad del material."),
    ]
    category = normalize(item.category)
    check = next(
        (tip for keys, tip in checks if any(k in category for k in keys)),
        "Confirma modelo, estado, accesorios y coste de envío.",
    )
    if item.state != State.AVAILABLE:
        verdict = "No consta disponible."
    elif v.get("owned") or v.get("duplicate"):
        verdict = "Revisa si ya lo tienes o si el anuncio está repetido."
    elif v.get("decision") == "discard":
        verdict = "Has descartado esta oferta."
    elif not v["affordable"]:
        verdict = "No encaja con tu presupuesto disponible."
    elif not v["in_range"]:
        verdict = "Fuera de los límites que has configurado."
    elif v["risk"]:
        verdict = "Hay riesgos que conviene aclarar."
    elif v["margin"] is None:
        verdict = "Faltan datos para estimar la ganancia."
    elif v["margin"] <= 0:
        verdict = "La reventa estimada no cubriría un beneficio."
    elif v["opportunity"]:
        verdict = "Merece la pena investigar. Hay margen estimado tras los gastos."
    elif v["days_mean"] is None:
        verdict = "Hay margen estimado, pero se desconoce el plazo de venta."
    else:
        verdict = "El margen estimado por sí solo no basta para decidir."
    return {
        "verdict": verdict,
        "check": check,
        "gaps": (v["risk"] + v["missing"])[:2],
        "expenses": v["cost"] - item.price + v["deductions"]
        if v["deductions"] is not None
        else None,
    }

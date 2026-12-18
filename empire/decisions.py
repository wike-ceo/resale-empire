"""Explainable decision engine classifying opportunities and detailing evidence, risks, and portfolio impact."""

from __future__ import annotations

from typing import Literal

Classification = Literal["verificable", "especulativa", "revision_manual"]


def classify_opportunity(
    valuation: dict,
    *,
    origin: str = "observado",
    comparable_count: int | None = None,
    has_risks: bool | None = None,
) -> Classification:
    """Distinguish verifiable opportunities, speculative ones, and items needing manual review."""
    comp = (
        comparable_count
        if comparable_count is not None
        else valuation.get("comparable_count", 0)
    )
    risks = has_risks if has_risks is not None else bool(valuation.get("risk"))
    confidence = valuation.get("confidence", "baja")

    if risks or valuation.get("bait") or valuation.get("duplicate"):
        return "revision_manual"
    if (
        origin != "observado"
        or comp < 3
        or confidence == "baja"
        or not valuation.get("opportunity", True)
    ):
        return "especulativa"
    return "verificable"


def explain_recommendation(
    offer: dict,
    *,
    available_cash: int,
    open_inventory: list[dict] | None = None,
    peer_offers: list[dict] | None = None,
) -> dict:
    """Build a complete, auditable explanation for a commercial recommendation."""
    valuation = offer.get("valuation", offer)
    cost = offer.get("cost", valuation.get("cost", 0))
    margin = offer.get("margin", valuation.get("margin", 0))
    score = offer.get("score", valuation.get("score", 0))
    comp_count = valuation.get("comparable_count", 0)
    confidence = valuation.get("confidence", "baja")
    risks = list(valuation.get("risk", []))
    origin = offer.get("origin", "observado")
    category = offer.get("category", "")

    classification = classify_opportunity(
        valuation,
        origin=origin,
        comparable_count=comp_count,
        has_risks=bool(risks),
    )

    # Capital commitment & inventory impact.
    cash_share = round(cost / available_cash, 4) if available_cash > 0 else 1.0
    inv = open_inventory or []
    same_cat_count = sum(
        1
        for i in inv
        if (i.get("category") or "").lower() == category.lower() and category
    )
    same_cat_capital = sum(
        i.get("total_cost", 0)
        for i in inv
        if (i.get("category") or "").lower() == category.lower() and category
    )

    # Why prioritized over peers.
    peers = [p for p in (peer_offers or []) if p.get("id") != offer.get("id")]
    if peers:
        higher_score = sum(1 for p in peers if p.get("score", 0) < score)
        priority_reason = (
            f"Supera en puntuación ({score}) a {higher_score} de {len(peers)} alternativas evaluadas "
            f"con margen neto estimado de {margin} céntimos."
        )
    else:
        priority_reason = (
            f"Única oportunidad evaluada en este corte (puntuación {score})."
        )

    # Invalidation factors.
    invalidation = []
    if risks:
        invalidation.extend(risks)
    if comp_count < 3:
        invalidation.append("Menos de 3 ventas comparables confirmadas.")
    if origin == "sintético":
        invalidation.append("Datos de origen sintético (no equivalen a mercado real).")
    if cash_share > 0.40:
        invalidation.append(
            f"Compromete el {cash_share:.0%} del capital disponible en una sola unidad."
        )
    if same_cat_count >= 2:
        invalidation.append(
            f"Ya existen {same_cat_count} unidades abiertas en la categoría '{category}'."
        )
    if not invalidation:
        invalidation.append(
            "Cambios bruscos de precio de mercado, defectos no declarados o costes ocultos de envío/reparación."
        )

    return {
        "id": offer.get("id", ""),
        "classification": classification,
        "why_opportunity": (
            f"Margen neto estimado de {margin} céntimos sobre coste total de {cost} céntimos "
            f"(puntuación {score}/100, confianza {confidence})."
        ),
        "supporting_evidence": {
            "origin": origin,
            "comparable_sales": comp_count,
            "confidence": confidence,
            "estimate": valuation.get("estimate"),
            "ai_advisory_only": True,
        },
        "invalidation_factors": invalidation,
        "capital_committed": {
            "cents": cost,
            "share_of_available": cash_share,
        },
        "potential_profit_cents": margin,
        "uncertainty": {
            "confidence": confidence,
            "forecast": offer.get("forecast"),
        },
        "inventory_impact": {
            "existing_same_category_units": same_cat_count,
            "existing_same_category_capital": same_cat_capital,
            "projected_category_capital": same_cat_capital + cost,
        },
        "priority_reason": priority_reason,
    }

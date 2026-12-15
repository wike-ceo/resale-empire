"""Importes en céntimos de euro. Evidencias sintéticas en la demo."""

from enum import StrEnum
from typing import Annotated, Literal, Protocol, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from security import clean_text, listing_url

Money = Annotated[int, Field(strict=True, ge=0, le=100_000_000)]
Label = Annotated[str, Field(min_length=1, max_length=80)]
Weight = Annotated[int, Field(strict=True, ge=0, le=100)]


class State(StrEnum):
    AVAILABLE = "disponible"
    RESERVED = "reservado"
    SOLD = "vendido confirmado"
    WITHDRAWN = "retirado"
    UNKNOWN = "desconocido"


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Evidence(Model):
    """Una venta comparable confirmada, nunca precio de anuncio."""

    sale_id: Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")]
    amount: Money = Field(gt=0)
    days: Annotated[int, Field(strict=True, ge=0, le=3650)] | None = None


class Listing(Model):
    external_id: Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")]
    title: Annotated[str, Field(min_length=1, max_length=150)]
    description: Annotated[str, Field(max_length=2000)]
    category: Label
    price: Money = Field(gt=0)
    currency: Literal["EUR"]
    state: State
    created: AwareDatetime
    updated: AwareDatetime
    sale_price: Money | None = Field(default=None, gt=0)
    favorites: Annotated[int, Field(strict=True, ge=0)] | None = None
    url: str | None = None
    sales: list[Evidence] = Field(default_factory=list, max_length=100)

    @field_validator("url")
    @classmethod
    def validate_url(cls, value):
        return listing_url(value) if value is not None else None

    @field_validator("title", "description", "category")
    @classmethod
    def safe_text(cls, value):
        if clean_text(value, 2000) != value:
            raise ValueError("Caracteres no permitidos")
        return value

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.created > self.updated:
            raise ValueError("Fechas incoherentes")
        if self.state != State.SOLD and self.sale_price is not None:
            raise ValueError("Venta sin confirmar")
        if len({s.sale_id for s in self.sales}) != len(self.sales):
            raise ValueError("Comparables duplicados")
        return self


class Weights(Model):
    margin: Weight = 40
    turnover: Weight = 15
    safety: Weight = 15
    capital: Weight = 10
    quality: Weight = 20

    @model_validator(mode="after")
    def positive(self) -> Self:
        if not sum(self.model_dump().values()):
            raise ValueError("Se necesita al menos un peso")
        return self


class Settings(Model):
    budget: Money = Field(default=50_000, gt=0)
    shipping: Money = 500
    protection: Money = 300
    repair: Money = 0
    selling: Money = 500
    interval: Annotated[int, Field(strict=True, ge=5, le=86400)] = 60
    query: Annotated[str, Field(max_length=100)] = ""
    categories: list[Label] = Field(default_factory=list, max_length=40)
    states: list[State] = Field(default_factory=list, max_length=5)
    risk_words: list[Label] = Field(
        default=["roto", "avería", "réplica"], max_length=40
    )
    minimum: Money = 0
    maximum: Money = 100_000_000
    min_score: Weight = 65
    weights: Weights = Field(default_factory=Weights)

    @model_validator(mode="after")
    def ranges(self) -> Self:
        if self.minimum > self.maximum:
            raise ValueError("Rango inválido")
        return self


class Source(Protocol):
    async def fetch(self) -> list[Listing]:
        """Devuelve una instantánea completa o lanza una excepción."""
        ...


class Analyst(Protocol):
    async def explain(self, item: Listing) -> str: ...


def evaluate(item: Listing, cfg: Settings) -> dict:
    text = f"{item.title} {item.description}".casefold()
    risk = [w for w in cfg.risk_words if w.casefold() in text]
    matches = (
        cfg.query.casefold() in text
        and (
            not cfg.categories
            or item.category.casefold() in {c.casefold() for c in cfg.categories}
        )
        and (not cfg.states or item.state in cfg.states)
        and cfg.minimum <= item.price <= cfg.maximum
    )
    cost = item.price + cfg.shipping + cfg.protection + cfg.repair + cfg.selling
    prices = sorted(s.amount for s in item.sales)
    days = [s.days for s in item.sales if s.days is not None]
    estimate = prices[(len(prices) - 1) // 4] if prices else None
    margin = estimate - cost if estimate is not None else None
    reliable = len(prices) >= 3 and prices[-1] <= prices[0] * 2
    missing = []
    if len(prices) < 3:
        missing.append("Menos de tres ventas comparables")
    elif not reliable:
        missing.append("Precios dispersos")
    if len(days) < 3:
        missing.append("Rotación sin evidencia suficiente")
    components = {
        "margin": max(0, min(100, (margin or 0) * 200 // cost)),
        "turnover": max(0, 100 - 2 * sum(days) // len(days)) if len(days) >= 3 else 0,
        "safety": 0 if risk else 100,
        "capital": max(0, 100 - cost * 100 // cfg.budget),
        "quality": 100 if reliable else 0,
    }
    weights = cfg.weights.model_dump()
    score = sum(components[k] * w for k, w in weights.items()) // sum(weights.values())
    return {
        "cost": cost,
        "estimate": estimate,
        "margin": margin,
        "roi": round(100 * margin / cost, 2) if margin is not None else None,
        "matches": matches,
        "risk": risk,
        "missing": missing,
        "score": score,
        "comparable_count": len(prices),
        "days_mean": round(sum(days) / len(days), 1) if len(days) >= 3 else None,
        "confidence": "suficiente" if reliable else "baja",
        "opportunity": bool(
            matches
            and reliable
            and not risk
            and cost <= cfg.budget
            and item.state == State.AVAILABLE
            and (margin or 0) > 0
            and score >= cfg.min_score
        ),
    }

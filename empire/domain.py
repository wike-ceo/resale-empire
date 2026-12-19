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

from security import clean_text, listing_url, photo_url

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
    sold_at: AwareDatetime | None = None
    verified: bool = Field(default=False, strict=True)
    amount: Money = Field(gt=0)
    days: Annotated[int, Field(strict=True, ge=0, le=3650)] | None = None


class Traits(Model):
    condition: Label | None = None
    version: Label | None = None
    warranty: Label | None = None
    accessories: list[Label] = Field(default_factory=list, max_length=12)
    defects: list[Label] = Field(default_factory=list, max_length=12)


class Listing(Traits):
    seller_ref: Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")] | None = None
    category_ids: list[Annotated[str, Field(pattern=r"^[0-9]{1,12}$")]] = Field(
        default_factory=list, max_length=32
    )
    location: Label | None = None
    photos: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("photos")
    @classmethod
    def validate_photos(cls, values):
        return [photo_url(v) for v in values]

    image_url: str | None = None
    shared_ref: Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")] | None = None
    feed: Literal["file", "browse"] = "file"
    delivery: Money | None = None

    @field_validator("image_url")
    @classmethod
    def validate_image(cls, value):
        return photo_url(value) if value is not None else None

    external_id: Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")]
    platform: Literal["demo", "wallapop", "ebay"] = "demo"
    origin: Literal["sintético", "observado", "sandbox"] = "sintético"
    brand: Label | None = None
    model: Label | None = None
    variant: Label | None = None
    price_confirmed: bool = Field(default=False, strict=True)
    title: Annotated[str, Field(min_length=1, max_length=150)]
    description: Annotated[str, Field(max_length=2000)]
    category: Label
    price: Money = Field(gt=0)
    currency: Literal["EUR"]
    state: State
    created: AwareDatetime
    updated: AwareDatetime
    sold_at: AwareDatetime | None = None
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
        if (
            self.url
            and self.platform != "demo"
            and ("/itm/" in self.url) != (self.platform == "ebay")
        ):
            raise ValueError("Destino de otra plataforma")
        if self.created > self.updated:
            raise ValueError("Fechas incoherentes")
        if (
            self.sold_at is not None
            and not self.created <= self.sold_at <= self.updated
        ):
            raise ValueError("Fecha de venta incoherente")
        if self.state != State.SOLD and (
            self.sale_price is not None or self.sold_at is not None
        ):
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


class Search(Model):
    query: Annotated[str, Field(max_length=80)] = ""
    category: Annotated[str, Field(max_length=80)] = ""
    category_id: Annotated[str, Field(pattern=r"^[0-9]{1,12}$")] | None = None
    platform: Literal["all", "ebay", "wallapop", "demo"] = "all"
    interval: Annotated[int, Field(strict=True, ge=5, le=86400)] = 300
    experimental: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def valid(self) -> Self:
        if not (self.category or self.query or self.category_id):
            raise ValueError("Búsqueda vacía")
        return self

    @property
    def term(self):
        return self.query or ("" if self.category_id else self.category)


class CategoryLimit(Model):
    product_limit: Money | None = None
    category_limit: Money | None = None
    allocation: Money | None = None
    minimum: Money | None = None
    maximum: Money | None = None
    budget: Money | None = None
    min_profit: Money | None = None
    min_roi_bps: Money | None = None

    @model_validator(mode="after")
    def valid(self) -> Self:
        if (
            self.minimum is not None
            and self.maximum is not None
            and self.minimum > self.maximum
        ):
            raise ValueError("Rango inválido")
        return self


class Settings(Model):
    alert_new: bool = Field(default=True, strict=True)
    alert_price: bool = Field(default=True, strict=True)
    alert_favorite: bool = Field(default=True, strict=True)
    telegram_inventory: bool = Field(default=False, strict=True)
    alert_inventory: bool = Field(default=True, strict=True)
    alert_market: bool = Field(default=True, strict=True)
    quiet_from: Annotated[int, Field(strict=True, ge=0, le=23)] = 0
    quiet_until: Annotated[int, Field(strict=True, ge=0, le=23)] = 0
    bypass_critical: bool = Field(default=False, strict=True)
    critical_score: Weight = 90
    hourly_limit: Annotated[int, Field(strict=True, ge=1, le=300)] = 20
    cooldown_minutes: Annotated[int, Field(strict=True, ge=1, le=1440)] = 30
    price_change_pct: Annotated[int, Field(strict=True, ge=1, le=100)] = 1
    market_change_pct: Annotated[int, Field(strict=True, ge=1, le=100)] = 15
    depreciation_pct: Annotated[int, Field(strict=True, ge=1, le=100)] = 15
    locked_days: Annotated[int, Field(strict=True, ge=1, le=3650)] = 30
    product_limit: Money | None = None
    category_limit: Money | None = None
    holding_daily: Money = 0
    stress_percent: Weight = 25
    risk_budget: Money | None = None
    commission_bps: Annotated[int, Field(strict=True, ge=0, le=10000)] = 0
    depreciation_bps: Annotated[int, Field(strict=True, ge=0, le=10000)] = 0
    hurdle_bps: Annotated[int, Field(strict=True, ge=0, le=10000)] = 0
    browse_pages: Annotated[int, Field(strict=True, ge=1, le=200)] = 50
    searches: list[Search] = Field(default_factory=list, max_length=40)
    category_limits: dict[Label, CategoryLimit] = Field(
        default_factory=dict, max_length=40
    )
    discovery: bool = Field(default=True, strict=True)
    exploration: Weight = 20
    candidates: Annotated[int, Field(strict=True, ge=1, le=20)] = 6
    browse_daily: Annotated[int, Field(strict=True, ge=1, le=5000)] = 1500
    browse_interval: Annotated[int, Field(strict=True, ge=20, le=86400)] = 120
    ai: Literal["rules", "openai", "providers"] = "rules"
    ai_photos: bool = Field(default=False, strict=True)
    ai_budget: Money = 0
    ai_reserve: Money = Field(default=5, gt=0)
    ai_daily: Annotated[int, Field(strict=True, ge=0, le=1000)] = 10

    budget: Money = Field(default=50_000, gt=0)
    shipping: Money = 500
    protection: Money = 300
    repair: Money = 0
    selling: Money = 500
    reserve: Money = 0
    other: Money = 0
    min_profit: Money = 0
    min_roi_bps: Annotated[int, Field(strict=True, ge=0, le=1_000_000)] = 0
    notifications: bool = Field(default=True, strict=True)
    adaptive: bool = Field(default=True, strict=True)
    retention: Annotated[int, Field(strict=True, ge=1, le=3650)] = 365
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
        if self.commission_bps + self.depreciation_bps > 10000:
            raise ValueError("Descuentos superiores al importe")
        if self.minimum > self.maximum:
            raise ValueError("Rango inválido")
        from .market import normalize

        names = {normalize(name) for name in self.category_limits}
        if len(names) != len(self.category_limits) or "" in names:
            raise ValueError("Categoría vacía o repetida")
        for rule in self.category_limits.values():
            low = rule.minimum if rule.minimum is not None else self.minimum
            high = rule.maximum if rule.maximum is not None else self.maximum
            if low > high:
                raise ValueError("Rango de categoría inválido")
        return self


class Source(Protocol):
    async def fetch(self) -> list[Listing]:
        """Devuelve una instantánea completa o lanza una excepción."""
        ...


class Analyst(Protocol):
    async def explain(self, item: Listing) -> str: ...


def evaluate(
    item: Listing, cfg: Settings, available: int | None = None, *, supply: int = 1
) -> dict:
    from .market import valuation

    return valuation(item, cfg, cfg.budget if available is None else available, supply)

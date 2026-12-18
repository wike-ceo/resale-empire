"""Chronological replay. No database, provider, credentials or side effects."""

import argparse
import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, ValidationError, model_validator

from .domain import Model, Money
from .finance import Key


class Scenario(Model):
    amount: Money = Field(default=1000000, gt=0)


class Event(Model):
    known_at: AwareDatetime
    item: Key
    kind: Literal["offer", "fill", "repair", "sell", "mark"]
    amount: Money = Field(gt=0)
    target: Money | None = Field(default=None, gt=0)
    category: Annotated[str, Field(min_length=1, max_length=80)] | None = None
    fees: Money = 0


class Replay(Model):
    capital: Money = Field(gt=0)
    reserve: Money = 0
    commission_bps: Annotated[int, Field(strict=True, ge=0, le=10000)] = 0
    origin: Literal["observado", "sintético", "sandbox"]
    trace: Key
    events: Annotated[list[Event], Field(min_length=1, max_length=20000)]

    @model_validator(mode="after")
    def consistent(self):
        if self.capital < self.reserve:
            raise ValueError("Reserva excesiva")
        states = {}
        last = None
        for e in self.events:
            if last is not None and last > e.known_at:
                raise ValueError("Orden de conocimiento incorrecto")
            last = e.known_at
            previous = states.get(e.item)
            if previous and previous[1] >= last:
                raise ValueError("Secuencia ambigua")
            if e.fees and e.kind not in ("sell", "fill"):
                raise ValueError("Gasto incompatible")
            if e.kind == "offer":
                if previous or not e.target or not e.category:
                    raise ValueError("Oferta incompleta o duplicada")
                state = "offer"
            else:
                if (
                    e.target
                    or e.category
                    or not previous
                    or previous[0] != ("offer" if e.kind == "fill" else "fill")
                ):
                    raise ValueError("Secuencia incompatible")
                state = "sell" if e.kind == "sell" else "fill"
            states[e.item] = state, last
        return self


class Wallet:
    """One virtual ledger for both observed event replay and hypothetical fills."""

    def __init__(self, capital):
        self.cash = self.peak = capital
        self.stock = {}
        self.exposure = {}
        self.realized = self.fees = self.repairs = self.losses = self.locked = 0
        self.buys = self.sold = self.drawdown = self.deficit = 0

    def buy(self, unit, category, amount, fees=0):
        cost = amount + fees
        if unit in self.stock or self.cash < cost:
            raise ValueError("Compra virtual inválida")
        self.stock[unit] = {"cost": cost, "category": category, "mark": None}
        self.exposure[category] = self.exposure.get(category, 0) + cost
        self.cash -= cost
        self.locked += cost
        self.fees += fees
        self.buys += 1

    def repair(self, unit, amount):
        row = self.stock[unit]
        row["cost"] += amount
        self.exposure[row["category"]] += amount
        self.cash -= amount
        self.locked += amount
        self.repairs += amount
        self.deficit = max(self.deficit, -self.cash)

    def sell(self, unit, amount, fees):
        row = self.stock.pop(unit)
        self.exposure[row["category"]] -= row["cost"]
        self.cash += amount - fees
        self.fees += fees
        self.locked -= row["cost"]
        profit = amount - fees - row["cost"]
        self.realized += profit
        self.losses += min(0, profit)
        self.sold += 1
        self.deficit = max(self.deficit, -self.cash)
        self.peak = max(self.peak, self.cash + self.locked)
        self.drawdown = max(self.drawdown, self.peak - self.cash - self.locked)
        return profit


def commission(amount, bps):
    return (amount * bps + 9999) // 10000


def replay(data, diversify, reinvest):
    book = Wallet(data.capital)
    intents = {}
    curve = []
    for event in data.events:
        unit = event.item
        amount = event.amount
        if event.kind == "offer":
            if event.target - commission(event.target, data.commission_bps) > amount:
                intents[unit] = (amount, event.category.casefold())
        elif event.kind == "fill" and unit in intents:
            limit, category = intents.pop(unit)
            room = book.cash - data.reserve - (0 if reinvest else max(0, book.realized))
            if amount + event.fees <= min(room, limit) and not (
                diversify and book.exposure.get(category)
            ):
                book.buy(unit, category, amount, event.fees)
        elif unit in book.stock:
            if event.kind == "repair":
                book.repair(unit, amount)
            elif event.kind == "mark":
                book.stock[unit]["mark"] = amount
            elif event.kind == "sell":
                book.sell(
                    unit, amount, event.fees + commission(amount, data.commission_bps)
                )
        curve.append(
            {
                "known_at": event.known_at.isoformat(),
                "event": event.kind,
                "item": unit,
                "cash": book.cash,
                "locked": book.locked,
                "realized": book.realized,
            }
        )
    return vars(book) | {
        "diversify": diversify,
        "reinvest": reinvest,
        "unfilled": len(intents),
        "curve": curve,
    }


def compare(data):
    return {
        "simulation": True,
        "trace": data.trace,
        "origin": data.origin,
        "results": [replay(data, d, r) for d in (False, True) for r in (False, True)],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        with args.file.open("rb") as f:
            raw = f.read(4_000_001)
        if len(raw) > 4_000_000:
            raise ValueError()
        data = Replay.model_validate_json(raw)
    except (OSError, ValueError, ValidationError):
        parser.error("Histórico incompatible o inaccesible")
    print(json.dumps(compare(data), ensure_ascii=False))


if __name__ == "__main__":
    main()

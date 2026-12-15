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


def replay(data, diversify, reinvest):
    cash = data.capital
    stock = {}
    categories = set()
    intents = {}
    realized = fees = repairs = losses = buys = sold = 0
    curve = []
    locked = 0

    def commission(amount):
        return (amount * data.commission_bps + 9999) // 10000

    for event in data.events:
        unit = event.item
        amount = event.amount
        if event.kind == "offer":
            if event.target - commission(event.target) > amount:
                intents[unit] = (amount, event.category.casefold())
        elif event.kind == "fill" and unit in intents:
            limit, category = intents.pop(unit)
            cost = amount + event.fees
            if (
                cost <= limit
                and cost <= cash - data.reserve - (0 if reinvest else max(0, realized))
                and not (diversify and category in categories)
            ):
                stock[unit] = {"cost": cost, "category": category, "mark": None}
                categories.add(category)
                cash -= cost
                buys += 1
                locked += cost
                fees += event.fees
        elif unit in stock:
            if event.kind == "repair":
                cash -= amount
                stock[unit]["cost"] += amount
                locked += amount
                repairs += amount
            elif event.kind == "mark":
                stock[unit]["mark"] = amount
            elif event.kind == "sell":
                row = stock.pop(unit)
                categories.discard(row["category"])
                charge = event.fees + commission(amount)
                fees += charge
                net = amount - charge
                cash += net
                locked -= row["cost"]
                realized += net - row["cost"]
                losses += min(0, net - row["cost"])
                sold += 1
        curve.append(
            {
                "known_at": event.known_at.isoformat(),
                "event": event.kind,
                "item": unit,
                "cash": cash,
                "locked": locked,
                "realized": realized,
            }
        )
    return {
        "diversify": diversify,
        "reinvest": reinvest,
        "cash": cash,
        "locked": locked,
        "realized": realized,
        "losses": losses,
        "fees": fees,
        "repairs": repairs,
        "buys": buys,
        "sold": sold,
        "unfilled": len(intents),
        "deficit": max(0, -min(c["cash"] for c in curve)),
        "stock": stock,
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

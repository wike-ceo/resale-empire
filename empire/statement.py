"""Replay committed journal deltas. Only allow-listed summary fields leave the server."""

import json
from collections import defaultdict, deque
from datetime import date, datetime
from typing import Literal

from pydantic import Field, model_validator

from .domain import Model
from .market import normalize
from .panel import Index, Short


class Report(Model):
    start: date | None = None
    end: date | None = None
    term: Short = ""
    platform: Short = ""
    category: Short = ""
    result: Literal["", "gain", "loss", "flat"] = ""
    kind: Short = ""
    page: int = Field(default=1, ge=1, le=1000000, strict=True)
    size: int = Field(default=30, ge=1, le=500, strict=True)
    through: Index | None = None

    @model_validator(mode="after")
    def dates(self):
        if self.start and self.end and self.end < self.start:
            raise ValueError("Intervalo inválido")
        return self


def report(db, query):
    db.execute("BEGIN")
    through = (
        query.through
        if query.through is not None
        else db.execute("SELECT coalesce(max(seq),0) FROM journal").fetchone()[0]
    )
    rows = db.execute(
        """SELECT j.seq,j.kind,j.stamp,j.item,j.delta,j.amount,j.available,j.initial,p.title,p.platform,p.origin,p.identity,
    json_extract(p.frame,'$.expected') forecast,json_extract(p.frame,'$.days') expected_days
    FROM journal j LEFT JOIN purchases p ON p.item=j.item WHERE j.seq<=? ORDER BY j.seq""",
        (through,),
    )
    costs = defaultdict(int)
    bought = {}
    profit = locked = units = count = income = spending = adjustments = 0
    history = deque(maxlen=query.page * query.size)
    points = {}
    for row in rows:
        r = dict(row)
        k, key, delta = r["kind"], r["item"], r["delta"]
        day = r["stamp"][:10]
        if query.end and day > query.end.isoformat():
            continue
        realized = days = None
        if k in ("buy", "expense", "repair", "maintenance"):
            if k == "buy":
                units += 1
                bought[key] = datetime.fromisoformat(r["stamp"])
            costs[key] -= delta
            locked -= delta
        elif k in ("sell", "return"):
            sign = 1 if k == "sell" else -1
            realized = delta - sign * costs[key]
            profit += realized
            locked -= sign * costs[key]
            units -= sign
            if key in bought:
                days = round(
                    (datetime.fromisoformat(r["stamp"]) - bought[key]).total_seconds()
                    / 86400,
                    2,
                )
        if query.start and day < query.start.isoformat():
            continue
        category = json.loads(r.pop("identity"))[1] if r["identity"] else None
        r.pop("identity", None)
        r.update(
            category=category,
            profit=realized,
            days=days,
            error=realized - r["forecast"]
            if k == "sell" and r["forecast"] is not None
            else None,
        )
        if (
            query.kind
            and k != query.kind
            or query.platform
            and normalize(query.platform) != normalize(r["platform"] or "")
            or query.term
            and normalize(query.term)
            not in normalize((key or "") + " " + (r["title"] or ""))
            or query.category
            and normalize(query.category) not in normalize(category or "")
            or query.result
            and (
                realized is None
                or query.result
                != ("gain" if realized > 0 else "loss" if realized < 0 else "flat")
            )
        ):
            continue
        if k in ("adjust", "initial", "available"):
            adjustments += delta
        elif delta > 0:
            income += delta
        else:
            spending -= delta
        point = points.setdefault(day, {"day": day, "income": 0, "spending": 0})
        if k not in ("adjust", "initial", "available"):
            point["income" if delta > 0 else "spending"] += abs(delta)
        point.update(
            cash=r["available"],
            profit=profit,
            units=units,
            locked=locked,
            equity=r["available"] + locked,
        )
        history.appendleft(r)
        count += 1
    series = list(points.values())
    if len(series) > 180:
        width = (len(series) + 179) // 180
        groups = [series[i : i + width] for i in range(0, len(series), width)]
        series = [
            g[-1] | {k: sum(r[k] for r in g) for k in ("income", "spending")}
            for g in groups
        ]
    return {
        "through": through,
        "count": count,
        "series": series,
        "rows": list(history)[(query.page - 1) * query.size :],
        "income": income,
        "spending": spending,
        "adjustments": adjustments,
    }

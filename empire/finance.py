"""Transactional cash journal. Money in EUR cents, no floating point writes."""

import sqlite3
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import Field

from .domain import Model, Money, Settings

Key = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")]


class Adjustment(Model):
    kind: Literal["initial", "available"]
    amount: Money


class Reconcile(Model):
    kind: Literal["adjust"]
    initial: Money
    available: Money


class Trade(Model):
    kind: Literal["buy", "expense", "sell"]
    item: Key
    amount: Money = Field(gt=0)


class Movement(Model):
    request_id: Key
    revision: Annotated[int, Field(strict=True, ge=0)]
    action: Annotated[Adjustment | Reconcile | Trade, Field(discriminator="kind")]


class Conflict(ValueError):
    """Retry after refreshing the ledger."""


def limits(cfg: Settings, available: int):
    fees = cfg.shipping + cfg.protection + cfg.repair + cfg.selling + cfg.other
    spendable = max(0, available - cfg.reserve)
    cap = min(cfg.budget, spendable) if cfg.adaptive else cfg.budget
    ceiling = min(cfg.maximum, cap - fees)
    return {
        "minimum": cfg.minimum,
        "maximum": max(0, ceiling),
        "fees": fees,
        "spendable": spendable,
        "suspended": min(ceiling, spendable - fees) < max(1, cfg.minimum),
    }


def balance(db):
    result = dict(
        db.execute("SELECT initial,available,revision FROM account").fetchone()
    )
    result.update(
        db.execute("""SELECT COALESCE(SUM(CASE WHEN proceeds IS NULL THEN cost ELSE 0 END),0) AS invested,
        COALESCE(SUM(proceeds),0) AS recovered,COALESCE(SUM(proceeds-cost),0) AS profit,
        count(proceeds) AS closed, count(*)-count(proceeds) AS open
        FROM inventory""").fetchone()
    )
    return result


def apply(db: sqlite3.Connection, operation: Movement):
    db.execute("BEGIN IMMEDIATE")
    old = db.execute(
        "SELECT payload FROM journal WHERE request_id=?", (operation.request_id,)
    ).fetchone()
    if old:
        if Movement.model_validate_json(old[0]) != operation:
            raise Conflict("Referencia reutilizada")
        return balance(db)
    account = balance(db)
    if operation.revision != account["revision"]:
        raise Conflict("Actualiza el saldo antes de registrar otro movimiento")
    action = operation.action
    initial, cash = account["initial"], account["available"]
    now = datetime.now(UTC).isoformat()
    amount = action.available if isinstance(action, Reconcile) else action.amount
    item = None
    if isinstance(action, Reconcile):
        initial, cash = action.initial, action.available
    elif isinstance(action, Adjustment):
        if action.kind == "initial":
            initial = amount
        else:
            cash = amount
    else:
        item = action.item
        stock = db.execute("SELECT * FROM inventory WHERE item=?", (item,)).fetchone()
        if action.kind == "buy":
            if stock:
                raise Conflict("Compra ya registrada")
            db.execute(
                "INSERT INTO inventory(item,cost,bought) VALUES(?,?,?)",
                (item, amount, now),
            )
            cash -= amount
        elif not stock or stock["proceeds"] is not None:
            raise Conflict("La unidad no está en inventario")
        elif action.kind == "expense":
            db.execute("UPDATE inventory SET cost=cost+? WHERE item=?", (amount, item))
            cash -= amount
        else:
            db.execute(
                "UPDATE inventory SET proceeds=?,sold=? WHERE item=?",
                (amount, now, item),
            )
            cash += amount
    if cash < 0:
        raise Conflict("Saldo insuficiente")
    db.execute(
        "UPDATE account SET initial=?,available=?,revision=revision+1", (initial, cash)
    )
    db.execute(
        """INSERT INTO journal(request_id,payload,stamp,kind,item,amount,delta,available,initial)
      VALUES(?,?,?,?,?,?,?,?,?)""",
        (
            operation.request_id,
            operation.model_dump_json(),
            now,
            action.kind,
            item,
            amount,
            cash - account["available"],
            cash,
            initial,
        ),
    )
    return balance(db)


def inventory(db, page, size):
    for row in db.execute(
        """SELECT i.*, json_extract(l.body,'$.title') AS title,
        json_extract(l.body,'$.origin') AS origin FROM inventory i
        LEFT JOIN listings l ON i.item=l.id ORDER BY sold IS NULL DESC,bought DESC,item LIMIT ? OFFSET ?""",
        (size, (page - 1) * size),
    ):
        data = dict(row)
        end = datetime.fromisoformat(row["sold"]) if row["sold"] else datetime.now(UTC)
        days = max(1, (end.date() - datetime.fromisoformat(row["bought"]).date()).days)
        data["days"] = days
        if row["sold"]:
            profit = row["proceeds"] - row["cost"]
            data.update(
                profit=profit,
                roi=round(100 * profit / row["cost"], 2),
                daily=round(profit / days, 2),
            )
        yield data

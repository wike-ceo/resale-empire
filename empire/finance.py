"""Transactional cash journal. Money in EUR cents, no floating point writes."""

import sqlite3
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, model_validator

from security import clean_text

from .domain import Model, Money, Settings

Key = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")]


def printable(text):
    if clean_text(text) != text:
        raise ValueError("Caracteres no permitidos")
    return text


Note = Annotated[str, Field(min_length=3, max_length=240), AfterValidator(printable)]


class Adjustment(Model):
    kind: Literal["initial", "available"]
    amount: Money


class Reconcile(Model):
    kind: Literal["adjust"]
    initial: Money
    available: Money


class Trade(Model):
    kind: Literal["buy", "expense", "repair", "maintenance", "return", "sell"]
    item: Key
    amount: Money = Field(gt=0)
    strategy: Literal["rápida", "equilibrada", "margen"] = "rápida"
    prediction: Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)] | None = None

    @model_validator(mode="after")
    def fields_for_purchase(self):
        if self.kind != "buy" and (
            self.prediction is not None or self.strategy != "rápida"
        ):
            raise ValueError("Solo se vinculan compras")
        return self


# Backwards compatible typed constructor for integrations that previously used Purchase.
class Purchase(Trade):
    kind: Literal["buy"] = "buy"


class Incident(Model):
    kind: Literal["incident"]
    item: Key
    note: Note
    amount: Annotated[int, Field(strict=True, ge=0, le=0)] = 0


class Movement(Model):
    request_id: Key
    revision: Annotated[int, Field(strict=True, ge=0)]
    action: Annotated[
        Adjustment | Reconcile | Trade | Incident,
        Field(discriminator="kind"),
    ]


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
            from .commercial import buy

            buy(db, action)
            cash -= amount
        elif action.kind == "return":
            if not stock or stock["proceeds"] != amount:
                raise Conflict("Se requiere devolución íntegra de la venta vigente")
            from .calibration import invalidate

            invalidate(db, item)
            cash -= amount
            db.execute(
                "UPDATE inventory SET proceeds=NULL,sold=NULL WHERE item=?", (item,)
            )
        elif action.kind == "incident":
            if not stock:
                raise Conflict("Falta unidad")
        elif not stock or stock["proceeds"] is not None:
            raise Conflict("La unidad no está en inventario")
        elif action.kind in ("expense", "repair", "maintenance"):
            db.execute("UPDATE inventory SET cost=cost+? WHERE item=?", (amount, item))
            cash -= amount
        else:
            db.execute(
                "UPDATE inventory SET proceeds=?,sold=? WHERE item=?",
                (amount, now, item),
            )
            cash += amount
    if cash < 0 or cash > 100_000_000:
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


def inventory(db, page, size, *, term="", mode="all", extra=False):
    from .market import normalize

    db.create_function("fold", 1, normalize, deterministic=True)
    needle = normalize(term)
    for row in db.execute(
        """SELECT i.*, json_extract(l.body,'$.title') AS title,
        json_extract(l.body,'$.origin') AS origin FROM inventory i
        LEFT JOIN listings l ON i.item=l.id
        LEFT JOIN inventory_meta m ON m.item=i.item
        LEFT JOIN purchases p ON p.item=i.item
        WHERE (?='all' OR (?='open' AND i.sold IS NULL) OR (?='sold' AND i.sold IS NOT NULL))
        AND (?='' OR instr(fold(i.item || ' ' || coalesce(m.title,'') || ' ' ||
        coalesce(p.title,'') || ' ' || coalesce(json_extract(l.body,'$.title'),'')),?))
        ORDER BY i.sold IS NULL DESC,i.bought DESC,i.item LIMIT ? OFFSET ?""",
        (mode, mode, mode, needle, needle, size + int(extra), (page - 1) * size),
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

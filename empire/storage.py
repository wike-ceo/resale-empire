"""One transaction per complete source snapshot. One local monitor per database."""

import json
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from security import notification_text

from . import (
    capital,
    catalog,
    cohorts,
    demand,
    discovery,
    finance,
    intelligence,
    inventory,
    learning,
    models,
    pagination,
)
from .domain import Listing, Settings, State

SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE config(id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL);
CREATE TABLE listings(id TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE observations(
 seq INTEGER PRIMARY KEY, id TEXT NOT NULL REFERENCES listings(id),
 observed TEXT NOT NULL, state TEXT NOT NULL, price INTEGER NOT NULL,
 sale_price INTEGER, favorites INTEGER, present INTEGER NOT NULL
);
CREATE INDEX timeline ON observations(id, seq);
CREATE TABLE opportunities(
 seq INTEGER PRIMARY KEY, id TEXT NOT NULL REFERENCES listings(id),
 price INTEGER NOT NULL, observed TEXT NOT NULL, title TEXT NOT NULL,
 cost INTEGER NOT NULL, estimate INTEGER NOT NULL, margin INTEGER NOT NULL,
 score INTEGER NOT NULL, UNIQUE(id, price)
);
PRAGMA user_version=1;
COMMIT;
"""


V2 = """
BEGIN IMMEDIATE;
CREATE TABLE account(initial INTEGER NOT NULL, available INTEGER NOT NULL CHECK(available>=0),
    revision INTEGER NOT NULL, running INTEGER NOT NULL);
INSERT INTO account SELECT json_extract(body,'$.budget'),json_extract(body,'$.budget'),0,0 FROM config;
CREATE TABLE journal(seq INTEGER PRIMARY KEY,request_id TEXT UNIQUE,payload TEXT NOT NULL,
    stamp TEXT,kind TEXT,item TEXT,amount INTEGER,delta INTEGER,available INTEGER,initial INTEGER);
CREATE TABLE inventory(item TEXT PRIMARY KEY,cost INTEGER NOT NULL,bought TEXT,proceeds INTEGER,sold TEXT);
CREATE TABLE sales(origin TEXT, platform TEXT, reference TEXT,product TEXT NOT NULL,body TEXT NOT NULL,
    PRIMARY KEY(origin,platform,reference));
CREATE INDEX sales_by_product ON sales(product);
CREATE TABLE outbox(seq INTEGER PRIMARY KEY REFERENCES opportunities(seq),
    status TEXT NOT NULL DEFAULT 'pending', attempts INTEGER NOT NULL DEFAULT 0, due REAL NOT NULL DEFAULT 0);
CREATE INDEX due_notifications ON outbox(status,due);
ALTER TABLE opportunities ADD COLUMN origin TEXT NOT NULL DEFAULT 'sintético';
ALTER TABLE opportunities ADD COLUMN url TEXT;
ALTER TABLE observations ADD COLUMN price_status TEXT NOT NULL DEFAULT 'no confirmado';
ALTER TABLE observations ADD COLUMN origin TEXT NOT NULL DEFAULT 'sintético';
CREATE INDEX expiry ON observations(observed);
CREATE INDEX by_stamp ON observations(id,observed DESC,seq DESC);
PRAGMA user_version=2;
COMMIT;
"""


V3 = """
BEGIN IMMEDIATE;
ALTER TABLE listings ADD COLUMN browse_until REAL;
CREATE INDEX live_listings ON listings(browse_until);
CREATE TABLE connectors(name TEXT PRIMARY KEY,calls INTEGER,failures INTEGER,items INTEGER,
    ms INTEGER,error TEXT,stamp TEXT,next_try REAL,partial INTEGER);
CREATE TABLE browse_calls(seq INTEGER PRIMARY KEY AUTOINCREMENT,query TEXT,stamp REAL,experimental INTEGER,term TEXT);
CREATE INDEX browse_time ON browse_calls(stamp);
CREATE TABLE watch_state(id TEXT PRIMARY KEY,stamp TEXT,matches INTEGER,runs INTEGER);
CREATE TABLE coverage(query TEXT,id TEXT,PRIMARY KEY(query,id));
CREATE INDEX coverage_by_id ON coverage(id);
CREATE TABLE ai_calls(seq INTEGER PRIMARY KEY,month TEXT,digest TEXT,stamp REAL,reserve INTEGER,
    tokens INTEGER DEFAULT 0,status TEXT DEFAULT 'error');
CREATE INDEX ai_time ON ai_calls(stamp);
CREATE TABLE ai_cache(digest TEXT,provider TEXT,body TEXT,hits INTEGER DEFAULT 0,PRIMARY KEY(digest,provider));
ALTER TABLE opportunities ADD COLUMN detail TEXT;
ALTER TABLE opportunities ADD COLUMN fingerprint TEXT;
CREATE UNIQUE INDEX alert_crosspost ON opportunities(fingerprint,price);
ALTER TABLE observations ADD COLUMN price_change INTEGER;
ALTER TABLE observations ADD COLUMN previous_state TEXT;
PRAGMA user_version=3;
COMMIT;
"""


class Store:
    def __init__(self, path: Path, *, initial_minimum=0):
        self.path = path
        self.queue_enabled = False
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self.connection() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                db.executescript(SCHEMA)
                version = 1
            if version == 1:
                db.execute(
                    "INSERT OR IGNORE INTO config VALUES(1,?)",
                    (Settings(minimum=initial_minimum).model_dump_json(),),
                )
                db.commit()
                db.executescript(V2)
                version = 2
            if version == 2:
                db.executescript(V3)
            elif version != 3:
                raise RuntimeError("Versión de esquema incompatible")
            extension = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='analytics_schema'"
            ).fetchone()
            if not extension:
                db.executescript(cohorts.EXTENSION)
            elif [r[0] for r in db.execute("SELECT version FROM analytics_schema")] != [
                1
            ]:
                raise RuntimeError("Versión de análisis incompatible")
            learning.ensure_learning_schema(db)

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path, timeout=3)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db

    @staticmethod
    def settings(db):
        return Settings.model_validate_json(
            db.execute("SELECT body FROM config").fetchone()[0]
        )

    def configure(self, cfg: Settings):
        with self.connection() as db:
            db.execute("UPDATE config SET body=?", (cfg.model_dump_json(),))
            db.execute("UPDATE outbox SET status='pending' WHERE status='suspended'")
            self.prune(db, cfg)

    def discovered(self, db, cfg):
        items = self.live_items(db)
        return discovery.candidates(
            items,
            catalog.analyze(db, items, cfg),
            cfg,
            finance.balance(db)["available"],
            db,
        )

    def current(self):
        with self.connection() as db:
            return self.settings(db)

    def interval(self):
        with self.connection() as db:
            cfg = self.settings(db)
            return min(
                cfg.interval, *([s.interval for s in cfg.searches] or [cfg.interval])
            )

    def desired(self, running=None):
        with self.connection() as db:
            if running is not None:
                db.execute("UPDATE account SET running=?", (running,))
            return bool(db.execute("SELECT running FROM account").fetchone()[0])

    def movement(self, operation: finance.Movement):
        with self.connection() as db:
            result = finance.apply(db, operation)
            db.execute("UPDATE outbox SET status='pending' WHERE status='suspended'")
            return result

    @staticmethod
    def items(db):
        return {
            key: Listing.model_validate_json(body)
            for key, body in db.execute("SELECT id,body FROM listings ORDER BY id")
        }

    @staticmethod
    def live_items(db, refresh=()):
        """Keep old Browse listings in the archive, outside current market analysis."""
        rows = db.execute(
            """SELECT id,body FROM listings WHERE browse_until IS NULL OR browse_until>=?
               OR id IN (SELECT value FROM json_each(?))
               OR id IN (SELECT item FROM inventory)
               ORDER BY id""",
            (time.time(), json.dumps(list(refresh))),
        )
        return {key: Listing.model_validate_json(body) for key, body in rows}

    @staticmethod
    def prune(db, cfg):
        cutoff = (datetime.now(UTC) - timedelta(days=cfg.retention)).isoformat()
        db.execute("DELETE FROM observations WHERE observed<?", (cutoff,))
        db.execute("DELETE FROM watch_state WHERE stamp<?", (cutoff,))
        db.execute("DELETE FROM daily_supply WHERE day<?", (cutoff[:10],))
        db.execute(
            "DELETE FROM browse_progress WHERE updated<?",
            (datetime.fromisoformat(cutoff).timestamp(),),
        )
        db.execute(
            "DELETE FROM coverage WHERE id IN (SELECT id FROM listings WHERE browse_until<?)",
            (time.time(),),
        )

    @staticmethod
    def accept(old, new):
        if (new.platform, new.origin) != (old.platform, old.origin):
            raise ValueError("Identidad distinta")
        if new.updated < old.updated:
            if old.feed != new.feed:
                return False
            raise ValueError("Instantánea obsoleta")
        return True

    def validate_export(self, items):
        """Isolate stale or contradictory exports before joining successful feeds."""
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                for item in items:
                    row = db.execute(
                        "SELECT body FROM listings WHERE id=?", (item.external_id,)
                    ).fetchone()
                    if row:
                        self.accept(Listing.model_validate_json(row[0]), item)
                catalog.record_sales(db, items)
            finally:
                db.rollback()

    def ingest(self, snapshot: list[Listing]) -> list[tuple[str, str]]:
        received = {item.external_id: item for item in snapshot}
        if len(received) != len(snapshot):
            raise ValueError("Identificador duplicado en origen")
        observed = datetime.now(UTC).isoformat()
        notifications = []
        new_alerts = set()
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            cfg = self.settings(db)
            previous = self.live_items(db, received)
            complete = getattr(snapshot, "complete", None)
            query = getattr(snapshot, "query", None)
            dropped = set()
            if query:
                scope_id = discovery.key(query)
                if not snapshot.partial:
                    old_ids = {
                        r[0]
                        for r in db.execute(
                            "SELECT id FROM coverage WHERE query=?", (scope_id,)
                        )
                    }
                    db.execute("DELETE FROM coverage WHERE query=?", (scope_id,))
                    dropped = {
                        k
                        for k in old_ids
                        if not db.execute(
                            "SELECT 1 FROM coverage WHERE id=?", (k,)
                        ).fetchone()
                    }
                db.executemany(
                    "INSERT OR IGNORE INTO coverage VALUES(?,?)",
                    [(scope_id, i.external_id) for i in snapshot if i.feed == "browse"],
                )

            for key, old in previous.items():
                if key in received:
                    new = received[key]
                    if not self.accept(old, new):
                        del received[key]
                elif complete is not None and not (
                    old.feed == "file"
                    and old.platform in complete
                    or old.feed == "browse"
                    and key in dropped
                ):
                    continue
                elif old.state in (State.AVAILABLE, State.RESERVED):
                    received[key] = old.model_copy(update={"state": State.UNKNOWN})
            present = {item.external_id for item in snapshot}
            catalog.record_sales(db, getattr(snapshot, "sale_sources", snapshot))
            values = catalog.analyze(db, previous | received, cfg)
            for key, item in received.items():
                value = values[key]
                prior = previous.get(key)
                if item != previous.get(key):
                    db.execute(
                        """INSERT INTO listings VALUES(?,?,?) ON CONFLICT(id) DO UPDATE
                        SET body=excluded.body,browse_until=excluded.browse_until""",
                        (
                            key,
                            item.model_dump_json(),
                            item.updated.timestamp() + 86400
                            if item.feed == "browse"
                            else None,
                        ),
                    )
                db.execute(
                    """INSERT INTO observations(id,observed,state,price,sale_price,favorites,present,price_status,origin,price_change,previous_state)
                            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        key,
                        observed,
                        item.state,
                        item.price,
                        item.sale_price,
                        item.favorites,
                        key in present,
                        value["price_status"],
                        item.origin,
                        item.price - prior.price
                        if prior and item.price != prior.price
                        else None,
                        prior.state if prior and prior.state != item.state else None,
                    ),
                )
                if (
                    key in present
                    and not value["duplicate"]
                    and not value["risk"]
                    and item.origin != "sandbox"
                ):
                    cohorts.append(
                        db,
                        item,
                        value["identity"],
                        datetime.fromisoformat(observed).timestamp(),
                        item.feed,
                    )
                if value["opportunity"]:
                    # Re-alert only on a new low, not a rebound or oscillation.
                    if db.execute(
                        "SELECT 1 FROM opportunities WHERE (id=? OR fingerprint=?) AND price<=?",
                        (key, discovery.crosspost(item), item.price),
                    ).fetchone():
                        continue
                    cursor = db.execute(
                        """INSERT INTO opportunities(id,price,observed,title,cost,estimate,margin,score,origin,url,detail,fingerprint)
                        VALUES(?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""",
                        (
                            key,
                            item.price,
                            observed,
                            item.title,
                            value["cost"],
                            value["estimate"],
                            value["margin"],
                            value["score"],
                            item.origin,
                            item.url,
                            json.dumps(discovery.rich_alert(item, value)),
                            discovery.crosspost(item),
                        ),
                    )
                    if cursor.rowcount:
                        new_alerts.add(key)
                        notifications.append(self.message(item, value))
                        if self.queue_enabled and cfg.notifications:
                            db.execute(
                                "INSERT INTO outbox(seq) VALUES(?)", (cursor.lastrowid,)
                            )
            current_supply = {
                values[key]["identity"]: values[key]["supply"] for key in received
            }
            db.executemany(
                "INSERT OR REPLACE INTO daily_supply VALUES(?,?,?)",
                [
                    (json.dumps(identity), observed[:10], active)
                    for identity, active in current_supply.items()
                ],
            )
            if query and getattr(snapshot, "page", None):
                pagination.record(db, query, snapshot.page, values, new_alerts)
            discovery.track(
                db, cfg, previous | received, values, finance.balance(db)["available"]
            )
            self.prune(db, cfg)
        return notifications

    @staticmethod
    def message(item, value):
        detail = discovery.rich_alert(item, value)
        lines = [
            f"{item.platform} · {item.origin} · Prioridad {detail['priority']}",
            f"Precio {item.price / 100:.2f} € · Coste {value['cost'] / 100:.2f} €",
            f"Reventa estimada {value['estimate'] / 100:.2f} € · Beneficio {value['margin'] / 100:.2f} € · ROI {value['roi']} %",
            f"Antigüedad {detail['age_minutes']} min · Plazo estimado {detail['days']} días",
            f"Confianza {detail['confidence']} · Riesgos: {', '.join(detail['risk']) or 'sin señales'}",
            *detail["reasons"],
            item.url,
            item.image_url,
        ]
        text = "\n".join(x for x in lines if x)
        return notification_text(item.title, text)

    def pending(self):
        with self.connection() as db:
            db.execute("BEGIN")
            candidates = db.execute(
                """SELECT o.seq,o.id,o.price,q.attempts FROM opportunities o JOIN outbox q USING(seq)
                WHERE q.status='pending' AND q.due<=? ORDER BY q.due, CASE json_extract(o.detail,'$.priority') WHEN 'alta' THEN 0 WHEN 'media' THEN 1 ELSE 2 END,o.seq LIMIT 1""",
                (time.time(),),
            ).fetchall()
            if not candidates:
                return []
            items = self.live_items(db)
            cfg = self.settings(db)
            if not cfg.notifications:
                return []
            values = catalog.analyze(db, items, cfg)
            seq, key, price, attempts = candidates[0]
            if key not in items:
                return [(seq, attempts, None, "cancelled")]
            value = values[key]
            if (
                items[key].price != price
                or value["owned"]
                or items[key].state != State.AVAILABLE
            ):
                return [(seq, attempts, None, "cancelled")]
            if not value["affordable"]:
                return [(seq, attempts, None, "suspended")]
            if not value["opportunity"]:
                return [(seq, attempts, None, "cancelled")]
            return [(seq, attempts, self.message(items[key], value), "pending")]

    def delivered(self, seq, attempts, status):
        with self.connection() as db:
            db.execute(
                "UPDATE outbox SET status=?, attempts=?,due=? WHERE seq=?",
                (
                    status,
                    attempts,
                    time.time() + min(3600, 5 * 2**attempts)
                    if status == "pending"
                    else 0,
                    seq,
                ),
            )

    def dashboard(
        self,
        page=1,
        size=24,
        mode="all",
        order="score",
        alert_page=1,
        catalog_page=1,
        stock_page=1,
        watch=None,
    ):
        with self.connection() as db:
            db.execute("BEGIN")
            cfg = self.settings(db)
            account = finance.balance(db)
            items = self.live_items(db)
            values = catalog.analyze(db, items, cfg)
            products, sectors = catalog.overview(items, values)
            generated = discovery.candidates(
                items, values, cfg, account["available"], db
            )
            jobs = discovery.watchlist(cfg, generated)
            histories = {
                r["id"]: dict(r) for r in db.execute("SELECT * FROM watch_state")
            }
            watches = [
                {
                    "key": k,
                    "query": s.model_dump(),
                    "matches": sum(discovery.matches(s, i) for i in items.values()),
                    "last": histories.get(k),
                }
                for k, s in jobs.items()
            ]
            rows = []
            for key, item in items.items():
                value = values[key]
                if watch in jobs and not discovery.matches(jobs[watch], item):
                    continue
                if not value["matches"] or (mode != "all" and not value[mode]):
                    continue
                rows.append(
                    {
                        "item": item.model_dump(
                            mode="json", exclude={"sales", "seller_ref"}
                        ),
                        "value": value,
                    }
                )

            def ranking(row):
                value = row["value"]
                rank = {
                    "new": datetime.fromisoformat(row["item"]["created"]).timestamp(),
                    "score": value["score"],
                    "margin": value["margin"],
                    "liquidity": value["components"]["turnover"],
                    "risk": -len(value["risk"]),
                    "confidence": value["confidence"] != "baja",
                }[order]
                return (
                    value["opportunity"] if order != "new" else True,
                    rank is not None,
                    rank,
                    value["score"],
                    datetime.fromisoformat(row["item"]["created"]).timestamp(),
                )

            rows.sort(key=ranking, reverse=True)
            selected = rows[(page - 1) * size : page * size]
            intelligence_report = demand.analyze(
                db,
                items,
                values,
                cfg,
                account["available"],
                {r["item"]["external_id"] for r in selected},
            )
            for row in selected:
                key = row["item"]["external_id"]
                item = items[key]
                if row["value"]["price_status"] == "confirmado":
                    old = db.execute(
                        """SELECT price FROM observations WHERE id=? AND present=1
                       AND price_status='confirmado' AND price!=? ORDER BY observed DESC,seq DESC LIMIT 1""",
                        (key, item.price),
                    ).fetchone()
                    if old:
                        row["value"]["change"] = item.price - old[0]
                row["value"]["favorites_daily"] = (
                    discovery.velocity(db, item) if item.favorites is not None else None
                )
                last = db.execute(
                    "SELECT previous_state FROM observations WHERE id=? AND previous_state IS NOT NULL ORDER BY seq DESC LIMIT 1",
                    (key,),
                ).fetchone()
                row["value"]["previous_state"] = last[0] if last else None
                if item.favorites is not None:
                    old = db.execute(
                        """SELECT favorites FROM observations WHERE id=? AND present=1
                       AND favorites IS NOT NULL AND favorites!=? ORDER BY observed DESC,seq DESC LIMIT 1""",
                        (key, item.favorites),
                    ).fetchone()
                    if old:
                        row["value"]["favorites_delta"] = item.favorites - old[0]
            alerts = [
                dict(row)
                for row in db.execute(
                    """SELECT o.*,q.status AS delivery FROM opportunities o
                LEFT JOIN outbox q USING(seq) ORDER BY o.seq DESC LIMIT 50 OFFSET ?""",
                    ((alert_page - 1) * 50,),
                )
            ]
            for alert in alerts:
                if alert["detail"]:
                    alert["detail"] = json.loads(alert["detail"])
            return {
                "analytics": intelligence_report,
                "coverage": pagination.summary(db),
                "watches": watches,
                "discovery": generated,
                "connectors": [dict(r) for r in db.execute("SELECT * FROM connectors")],
                "browse_usage": db.execute(
                    "SELECT count(*) FROM browse_calls WHERE stamp>?",
                    (time.time() - 86400,),
                ).fetchone()[0],
                "ai_stats": intelligence.stats(db),
                "settings": cfg.model_dump(mode="json"),
                "rows": selected,
                "total": len(rows),
                "alerts": alerts,
                "alert_count": db.execute(
                    "SELECT COUNT(*) FROM opportunities"
                ).fetchone()[0],
                "queue": dict(
                    db.execute("SELECT status,count(*) FROM outbox GROUP BY status")
                ),
                "capital": account,
                "limits": finance.limits(cfg, account["available"]),
                "inventory": list(finance.inventory(db, stock_page, size)),
                "journal": [
                    dict(r)
                    for r in db.execute(
                        "SELECT stamp,kind,item,amount,delta,available,initial FROM journal ORDER BY seq DESC LIMIT 50"
                    )
                ],
                "catalog": products[(catalog_page - 1) * size : catalog_page * size],
                "product_count": len(products),
                "sectors": sectors,
            }

    def history(self, key: str, page=1, size=100):
        with self.connection() as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT * FROM observations WHERE id=? ORDER BY observed DESC,seq DESC LIMIT ? OFFSET ?",
                    (key, size, (page - 1) * size),
                )
            ]

    def sales(self, key: str, page=1, size=100):
        with self.connection() as db:
            row = db.execute("SELECT body FROM listings WHERE id=?", (key,)).fetchone()
            if not row:
                return []
            items = self.items(db)
            known = {
                tuple(json.loads(r[0]))
                for r in db.execute("SELECT DISTINCT product FROM sales")
            }
            known.update(catalog.product(i) for i in items.values() if i.model)
            identity = json.dumps(catalog.identify({key: items[key]}, known)[key])
            return [
                dict(json.loads(body), platform=platform, origin=origin)
                for origin, platform, body in db.execute(
                    """SELECT origin,platform,body FROM sales
                       WHERE product=? ORDER BY julianday(json_extract(body,'$.sold_at')) DESC,reference
                       LIMIT ? OFFSET ?""",
                    (identity, size, (page - 1) * size),
                )
            ]

    def record_decision(self, data: learning.DecisionInput) -> dict:
        with self.connection() as db:
            return learning.record_decision(db, data)

    def record_outcome(self, data: learning.OutcomeInput) -> dict:
        with self.connection() as db:
            return learning.record_outcome(db, data)

    def inventory_analysis(self) -> dict:
        with self.connection() as db:
            cfg = self.settings(db)
            return inventory.analyze_inventory(db, cfg)

    def upsert_inventory_meta(self, meta: inventory.InventoryMetaInput) -> dict:
        with self.connection() as db:
            return inventory.upsert_inventory_meta(db, meta)

    def models_overview(self, data_scope: learning.Scope = "personal") -> dict:
        with self.connection() as db:
            return {
                **models.list_models(db),
                "active": models.get_active_model(db),
                "diagnostics": models.detect_diagnostics(db, data_scope=data_scope),
            }

    def evaluate_model(
        self,
        *,
        data_scope: learning.Scope = "personal",
        shadow: bool = False,
        auto_promote: bool = True,
    ) -> dict:
        with self.connection() as db:
            return models.train_and_evaluate(
                db, data_scope=data_scope, shadow=shadow, auto_promote=auto_promote
            )

    def rollback_model(self, version: str) -> dict:
        with self.connection() as db:
            return models.rollback_model(db, version)

    def activate_model(self, version: str) -> dict:
        with self.connection() as db:
            return models.activate_experimental_model(db, version)

    def performance(self, data_scope: learning.Scope = "personal") -> dict:
        """Commercial performance dashboard metrics (strictly read-only)."""
        with self.connection() as db:
            cfg = self.settings(db)
            acct = finance.balance(db)
            inv = inventory.analyze_inventory(db, cfg)
            errs = learning.prediction_errors(db, data_scope=data_scope)
            decs = learning.list_decisions(db, data_scope=data_scope, limit=50)
            mod_info = models.list_models(db)
            diag = models.detect_diagnostics(db, data_scope=data_scope)

            # Capital evolution from journal.
            evolution = [
                dict(r)
                for r in db.execute(
                    "SELECT stamp, kind, available, initial, delta FROM journal ORDER BY seq ASC LIMIT 200"
                )
            ]

            # Category and platform profitability from closed personal outcomes.
            by_cat: dict[str, dict] = {}
            by_plat: dict[str, dict] = {}
            days_list = []
            for d in db.execute(
                """SELECT d.category, d.platform, o.net_profit, o.actual_buy_price,
                          o.actual_costs, o.actual_repairs, o.actual_days
                   FROM decisions d
                   JOIN outcomes o ON o.decision_id = d.decision_id
                   WHERE d.data_scope = ? AND o.status = 'closed'""",
                (data_scope,),
            ).fetchall():
                cost = (
                    (d["actual_buy_price"] or 0)
                    + (d["actual_costs"] or 0)
                    + (d["actual_repairs"] or 0)
                )
                prof = d["net_profit"] or 0
                if d["actual_days"] is not None:
                    days_list.append(d["actual_days"])
                for bucket, key in (
                    (by_cat, d["category"] or "sin_categoria"),
                    (by_plat, d["platform"] or "desconocida"),
                ):
                    entry = bucket.setdefault(
                        key, {"trades": 0, "cost": 0, "profit": 0}
                    )
                    entry["trades"] += 1
                    entry["cost"] += cost
                    entry["profit"] += prof

            for bucket in (by_cat, by_plat):
                for entry in bucket.values():
                    entry["roi"] = (
                        round(entry["profit"] / entry["cost"], 4)
                        if entry["cost"] > 0
                        else 0.0
                    )

            realized_roi = (
                round(acct["profit"] / acct["initial"], 4)
                if acct["initial"] > 0
                else 0.0
            )
            avg_sale_days = (
                round(sum(days_list) / len(days_list), 1) if days_list else None
            )

            # Emerging markets from market_exploration.
            emerging = [
                dict(r)
                for r in db.execute(
                    "SELECT * FROM market_exploration ORDER BY personal_profit DESC, opportunities_found DESC LIMIT 20"
                )
            ]

            return {
                "data_scope": data_scope,
                "account": acct,
                "realized_roi": realized_roi,
                "avg_sale_days": avg_sale_days,
                "capital_evolution": evolution,
                "inventory_summary": inv["summary"],
                "by_category": by_cat,
                "by_platform": by_plat,
                "prediction_errors": errs,
                "models": {
                    "active": models.get_active_model(db),
                    "versions_count": len(mod_info["versions"]),
                    "diagnostics": diag,
                },
                "emerging_markets": emerging,
                "recent_recommendations": decs[:20],
            }

    def capital_scenarios(self, capitals: tuple[int, ...] | None = None) -> dict:
        """Read-only multi-capital scenario analysis without modifying real balance."""
        dash = self.dashboard(page=1, size=100, mode="all", order="score")
        with self.connection() as db:
            cfg = self.settings(db)
            acct = finance.balance(db)
        candidates = []
        for row in dash.get("listings", []):
            forecast = row.get("forecast")
            if forecast and "cost" in row and "margin" in row:
                candidates.append(
                    {
                        "id": row.get("external_id", row.get("id", "")),
                        "title": row.get("title", ""),
                        "category": row.get("category", ""),
                        "cost": row["cost"],
                        "margin": row["margin"],
                        "risk_penalty": min(0.5, 0.1 * len(row.get("risk", []))),
                        "forecast": forecast,
                    }
                )
        tiers = capitals or capital.STANDARD_SCENARIOS_CENTS
        return {
            "real_balance_unchanged": True,
            "current_available": acct["available"],
            "current_initial": acct["initial"],
            "scenarios": capital.multi_capital_scenarios(
                candidates,
                cfg,
                capitals=tiers,
                immobilized_cents=acct["invested"],
            ),
        }

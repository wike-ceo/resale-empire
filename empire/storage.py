"""One transaction per complete source snapshot. One local monitor per database."""

import hashlib
import json
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from security import notification_text

from . import alerts as notices
from . import (
    calibration,
    capital,
    catalog,
    cohorts,
    commercial,
    decisions,
    demand,
    discovery,
    dispatch,
    finance,
    intelligence,
    inventory,
    learning,
    models,
    observation,
    pagination,
    panel,
)
from .domain import Listing, Settings, State
from .survival import estimate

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
        self.ready = False
        self.observing = False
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
            commercial.prepare_names(db)
            learning.ensure_learning_schema(db)
            models.get_active_model(db)
            commercial.migrate(db)
            notices.migrate(db)
            panel.migrate(db)
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                """CREATE TABLE IF NOT EXISTS mobile_schema(
                   version INTEGER PRIMARY KEY CHECK(version=1),
                   book TEXT NOT NULL CHECK(length(book)=32))"""
            )
            identities = db.execute("SELECT version,book FROM mobile_schema").fetchall()
            if not identities:
                db.execute(
                    "INSERT INTO mobile_schema VALUES(1,lower(hex(randomblob(16))))"
                )
            elif len(identities) != 1 or identities[0]["version"] != 1:
                raise RuntimeError("Versión móvil incompatible")
            self.book = db.execute("SELECT book FROM mobile_schema").fetchone()[0]

            self.observing = (
                db.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='observation_trial'"
                ).fetchone()
                is not None
            )
        self.ready = True

    @contextmanager
    def connection(self):
        with closing(
            sqlite3.connect(
                self.path.resolve().as_uri() + "?mode=rw" if self.ready else self.path,
                timeout=3,
                uri=self.ready,
            )
        ) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA synchronous=FULL")
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA recursive_triggers=ON")
            with db:
                yield db

    @staticmethod
    def settings(db):
        return Settings.model_validate_json(
            db.execute("SELECT body FROM config").fetchone()[0]
        )

    @staticmethod
    def settings_digest(cfg: Settings):
        return hashlib.sha256(cfg.model_dump_json().encode()).hexdigest()

    def configure(self, cfg: Settings, expected=None):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            if expected and expected != self.settings_digest(self.settings(db)):
                raise finance.Conflict("Configuración modificada")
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

    def movement_status(self, operation: finance.Movement):
        """Read only. Absence at this instant is not proof of failure."""
        with self.connection() as db:
            row = db.execute(
                "SELECT payload FROM journal WHERE request_id=?",
                (operation.request_id,),
            ).fetchone()
            if row and finance.Movement.model_validate_json(row[0]) != operation:
                raise finance.Conflict("Referencia reutilizada")
            return {
                "request_id": operation.request_id,
                "committed": bool(row),
                "book": self.book,
            }

    def movement(self, operation: finance.Movement):
        with self.connection() as db:
            if self.observing:
                raise finance.Conflict("Solo observación")
            result = finance.apply(db, operation)
            if db.total_changes == 0:  # Retry already acknowledged by the journal.
                return result
            stage = {
                "buy": "en inventario",
                "repair": "en reparación",
                "return": "devuelto",
                "sell": "vendido",
            }.get(operation.action.kind)
            if stage:
                panel.record_step(db, operation.action.item, stage, result["revision"])
            if operation.action.kind == "buy":
                db.execute(
                    """UPDATE outbox SET status='cancelled' WHERE status IN ('suspended','pending') AND event IN
                    (SELECT id FROM notice WHERE item=? AND opportunity IS NOT NULL)""",
                    (operation.action.item,),
                )
            if operation.action.kind == "sell":
                db.execute(
                    "DELETE FROM signal_state WHERE kind IN ('aging','depreciation') AND subject=?",
                    (operation.action.item,),
                )
                db.execute(
                    """UPDATE outbox SET status='cancelled' WHERE status='pending' AND event IN
                    (SELECT id FROM notice WHERE item=? AND kind IN ('aging','depreciation'))""",
                    (operation.action.item,),
                )
            if (
                operation.action.kind == "sell"
                and result["revision"] == operation.revision + 1
            ):
                count = db.execute(
                    "SELECT COUNT(*) FROM inventory JOIN purchases USING(item) WHERE sold IS NOT NULL AND prediction IS NOT NULL AND origin='observado'"
                ).fetchone()[0]
                if count >= 20 and count % 5 == 0:
                    calibration.propose(db)
            db.execute("UPDATE outbox SET status='pending' WHERE status='suspended'")
            return result

    def scenarios(self, amount, *, tiers=None):
        results = []
        with self.connection() as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            cfg = self.settings(db)
            items = self.live_items(db)
            for cash in sorted(
                tiers or {*capital.STANDARD_SCENARIOS_CENTS, 1000000, amount}
            ):
                values = catalog.analyze(db, items, cfg, cash=cash)
                report = demand.analyze(
                    db, items, values, cfg, cash, set(), benchmark=True
                )
                portfolios = {}
                for origin, plan in report["portfolios"].items():
                    portfolios[origin] = {
                        k: v
                        for k, v in plan.items()
                        if k
                        not in (
                            "picks",
                            "best_single",
                            "recovery_curve",
                            "correlations",
                        )
                    }
                    portfolios[origin]["units"] = len(plan["picks"])
                    portfolios[origin]["composition"] = [
                        {
                            k: p[k]
                            for k in (
                                "id",
                                "title",
                                "cost",
                                "category",
                                "expected",
                                "days",
                                "risk_amount",
                            )
                        }
                        for p in plan["picks"]
                    ]
                    portfolios[origin]["recovery_curve"] = plan["recovery_curve"]
                results.append({"cash": cash, "portfolios": portfolios})
        return results

    def decide(self, cmd):
        with self.connection() as db:
            commercial.decide(db, cmd)

    def change_model(self, cmd):
        with self.connection() as db:
            return calibration.change(db, cmd)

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
        ts = datetime.fromisoformat(cutoff).timestamp()
        db.execute(
            "DELETE FROM outbox WHERE status NOT IN ('pending','suspended') AND event IN (SELECT id FROM notice WHERE stamp<? AND opportunity IS NULL)",
            (ts,),
        )
        db.execute(
            "DELETE FROM notice WHERE stamp<? AND opportunity IS NULL AND NOT EXISTS(SELECT 1 FROM outbox WHERE event=notice.id)",
            (ts,),
        )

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
        if self.observing and any(item.origin != "observado" for item in snapshot):
            raise ValueError("Origen no comercial")
        received = {item.external_id: item for item in snapshot}
        if len(received) != len(snapshot):
            raise ValueError("Identificador duplicado en origen")
        notifications = []
        new_alerts = {}
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            cfg = self.settings(db)
            observed = datetime.now(UTC).isoformat()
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
            # Register the entire batch before computing any frozen outcome.
            for key, item in received.items():
                value = values[key]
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
            samples = None
            models = calibration.pair(db)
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
                        if samples is None:
                            samples = cohorts.cohorts(
                                db, datetime.fromisoformat(observed).timestamp()
                            )
                        commercial.freeze(
                            db,
                            cursor.lastrowid,
                            item,
                            value,
                            cfg,
                            observed,
                            models,
                            estimate(samples[value["identity"]]),
                        )
                        new_alerts[key] = cursor.lastrowid
                        notifications.append(self.message(item, value))
            notices.capture(
                db,
                cfg,
                self.queue_enabled,
                observed,
                received,
                previous,
                values,
                new_alerts,
                samples,
            )
            notices.stock(db, cfg, self.queue_enabled, time.time(), values)
            for unit, identity in db.execute(
                "SELECT item,identity FROM inventory JOIN purchases USING(item) WHERE sold IS NULL"
            ):
                v = values.get(unit)
                if (
                    v
                    and identity == json.dumps(v["identity"])
                    and v["comparable_count"] >= 3
                    and v["estimate"] is not None
                ):
                    db.execute(
                        "INSERT OR REPLACE INTO marks VALUES(?,?,?)",
                        (unit, observed[:10], v["estimate"]),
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
                pagination.record(db, query, snapshot.page, values, set(new_alerts))
            discovery.track(
                db, cfg, previous | received, values, finance.balance(db)["available"]
            )
            if self.observing:
                observation.record(
                    db,
                    received,
                    present,
                    previous,
                    values,
                    new_alerts,
                    getattr(snapshot, "overlap", 0),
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

    def pending(self, claim=False):
        return dispatch.pending(self, claim)

    def delivered(self, seq, attempts, status, lease=None, **info):
        dispatch.finish(self, seq, attempts, status, lease, **info)

    def favorite(self, cmd):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            if cmd.enabled:
                if not db.execute(
                    "SELECT 1 FROM listings WHERE id=?", (cmd.item,)
                ).fetchone():
                    raise ValueError("Anuncio desconocido")
                db.execute(
                    "INSERT OR IGNORE INTO favorites VALUES(?,?)",
                    (cmd.item, time.time()),
                )
            else:
                db.execute("DELETE FROM favorites WHERE item=?", (cmd.item,))
                db.execute(
                    """UPDATE outbox SET status='cancelled' WHERE status='pending' AND event IN
                 (SELECT id FROM notice WHERE item=? AND kind IN ('favorite','price') AND opportunity IS NULL)""",
                    (cmd.item,),
                )
        return cmd

    def notice_revision(self):
        with self.connection() as db:
            return db.execute(
                "SELECT coalesce((SELECT seq FROM sqlite_sequence WHERE name='notice'),0)"
            ).fetchone()[0]

    def notices(self, after=0, size=30, before=None):
        with self.connection() as db:
            db.execute("BEGIN")
            page = notices.history(db, after=after, size=size, before=before)
            threshold = self.settings(db).critical_score
            for event in page["items"]:
                event["critical"] = event["priority"] >= threshold
            page["high_water"] = db.execute(
                "SELECT coalesce((SELECT seq FROM sqlite_sequence WHERE name='notice'),0)"
            ).fetchone()[0]
            return page

    def heartbeat(self):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            now = time.time()
            db.execute("UPDATE service SET heartbeat=?", (now,))
            db.execute("DELETE FROM transport_calls WHERE stamp<=?", (now - 3600,))
            return notices.stock(db, self.settings(db), self.queue_enabled, now)

    def cycle(self, stamp, elapsed, failed):
        with self.connection() as db:
            db.execute(
                "UPDATE service SET last_success=COALESCE(?,last_success),cycle_ms=?,failures=failures+?",
                (stamp, elapsed, int(failed)),
            )

            if self.observing:
                metrics = observation.resources(self.path)
                observation.count(
                    db,
                    {
                        "ciclos": 1,
                        "ciclos con error": failed,
                        "duración total ms": elapsed,
                        "suma CPU centésimas": round(metrics["cpu"] * 100),
                        "suma memoria KiB": (metrics["rss"] or 0) // 1024,
                    },
                )

    def stock_page(self, query):
        """Filter before LIMIT. Reuse the dashboard valuation and unit details."""
        with self.connection() as db:
            db.execute("BEGIN")
            page = list(
                finance.inventory(
                    db,
                    query.page,
                    query.size,
                    term=query.term,
                    mode=query.mode,
                    extra=True,
                )
            )
            stock = page[: query.size]
            if stock:
                cfg = self.settings(db)
                items = self.live_items(db)
                values = catalog.analyze(db, items, cfg)
                visible = {r["item"]: r for r in stock}
                now = datetime.now(UTC)
                for r in calibration.linked(db):
                    key = r["item"]
                    if key in visible:
                        info = commercial.stock_plan(r, values.get(key), cfg, now)
                        commercial.attach_unit(db, visible[key], r, info)
                panel.add_steps(db, stock, items)
            return {"inventory": stock, "more": len(page) > query.size}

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
        filters=None,
        rows_only=False,
        *,
        analysis_cache=None,
    ):
        with self.connection() as db:
            db.execute("BEGIN")
            cfg = self.settings(db)
            account = finance.balance(db)
            if analysis_cache:
                items, base = analysis_cache["catalog"]
            else:
                items = self.live_items(db)
                base = catalog.analyze(db, items, cfg)
                if analysis_cache is not None:
                    analysis_cache["catalog"] = items, base
            # Ranks, forecasts and details are added to each valuation per request.
            values = (
                {k: v.copy() for k, v in base.items()}
                if analysis_cache is not None
                else base
            )
            generated = (
                discovery.candidates(items, values, cfg, account["available"], db)
                if watch or not rows_only
                else []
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
            # This also annotates each offer with its price and popularity ranks.
            products, sectors = catalog.overview(items, values)
            filters = filters or panel.Filters()
            now, saved = panel.prepare(db, items, values, filters, order)
            rows = []
            for key, item in items.items():
                value = values[key]
                if not filters.ids and (
                    (watch in jobs and not discovery.matches(jobs[watch], item))
                    or not value["matches"]
                    or (mode != "all" and not value[mode])
                ):
                    continue
                if filters.includes(item, value, now, saved):
                    rows.append({"item": item, "value": value})
            rows.sort(key=lambda r: panel.rank(r, order), reverse=True)
            selected = rows[(page - 1) * size : page * size]
            from .market import brief

            for r in selected:
                r["value"]["brief"] = brief(r["item"], r["value"])
                r["item"] = r["item"].model_dump(
                    mode="json", exclude={"sales", "seller_ref", "shared_ref"}
                )
            intelligence_report = demand.analyze(
                db,
                items,
                values,
                cfg,
                account["available"],
                {r["item"]["external_id"] for r in selected},
                rows_only=rows_only,
            )
            peers = {}
            for k, v in values.items():
                if v["opportunity"]:
                    peers.setdefault(items[k].origin, []).append(
                        {"id": k, "score": v["score"]}
                    )
            stock_by_origin = {}
            for unit in calibration.linked(db):
                if not unit["sold"] and unit["identity"]:
                    stock_by_origin.setdefault(unit["origin"], []).append(
                        {"category": unit["identity"][1], "total_cost": unit["cost"]}
                    )
            for row in selected:
                key = row["item"]["external_id"]
                if row["value"]["opportunity"]:
                    origin = items[key].origin
                    row["value"]["explanation"] = decisions.explain_recommendation(
                        {
                            "id": key,
                            "category": row["value"]["identity"][1],
                            "origin": origin,
                            "valuation": row["value"],
                        },
                        available_cash=account["available"],
                        peer_offers=peers[origin],
                        open_inventory=stock_by_origin.get(origin),
                    )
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
            if rows_only:
                return {"rows": selected, "total": len(rows)}
            markets = discovery.classify_markets(items, values, db)
            observed = [m for m in markets if m["origin"] == "observado"]
            intelligence_report["markets"] = markets[:20]
            intelligence_report["allocation_preview"] = (
                discovery.balance_exploration(
                    observed, exploration_ratio=cfg.exploration / 100
                )
                if observed and cfg.exploration
                else None
            )
            alerts = [
                dict(row)
                for row in db.execute(
                    """SELECT o.*,q.status AS delivery FROM opportunities o
                LEFT JOIN outbox q USING(seq) ORDER BY o.seq DESC LIMIT 50 OFFSET ?""",
                    ((alert_page - 1) * 50,),
                )
            ]
            for alert in alerts:
                commercial.attach(db, alert)
                if alert["detail"]:
                    alert["detail"] = json.loads(alert["detail"])
            batch = list(finance.inventory(db, stock_page, size, extra=True))
            stock = batch[:size]
            performance = commercial.performance(db, stock, values, cfg)
            favorites = [
                dict(r)
                for r in db.execute("""SELECT f.item,json_extract(l.body,'$.title') title,json_extract(l.body,'$.state') state,
              json_extract(l.body,'$.price') price FROM favorites f JOIN listings l ON l.id=f.item ORDER BY f.added DESC""")
            ]
            panel.add_steps(db, stock, items)
            panel.favorites_detail(db, favorites, items, values)
            service = dict(db.execute("SELECT * FROM service").fetchone())
            service["attempts_hour"] = db.execute(
                "SELECT count(*) FROM transport_calls WHERE stamp>?",
                (time.time() - 3600,),
            ).fetchone()[0]
            service["quiet"] = dispatch.quiet(cfg, time.time())
            service["worker_stale"] = (
                not service["heartbeat"] or time.time() - service["heartbeat"] > 90
            )
            service["oldest_pending"] = db.execute(
                "SELECT min(stamp) FROM notice JOIN outbox ON event=id WHERE status='pending'"
            ).fetchone()[0]
            connectors = [dict(r) for r in db.execute("SELECT * FROM connectors")]
            for c in connectors:
                gap = (
                    datetime.now(UTC) - datetime.fromisoformat(c["stamp"])
                ).total_seconds()
                interval = (
                    cfg.browse_interval
                    if c["name"] in ("browse", "wallapop_live")
                    else cfg.interval
                )
                c["inactive"] = gap > max(90, 3 * interval)
                c["cooling"] = c["next_try"] > time.time()

            return {
                "summary": panel.overview(db, items, values, now),
                "performance": performance,
                "models": calibration.report(db),
                "analytics": intelligence_report,
                "coverage": pagination.summary(db),
                "listing_categories": sorted(
                    {item.category for item in items.values()}
                ),
                "watches": watches,
                "discovery": generated,
                "connectors": connectors,
                "service": service,
                "favorites": favorites,
                "notifications": notices.history(db, before=2**63 - 1, size=12),
                "browse_usage": db.execute(
                    "SELECT count(*) FROM browse_calls WHERE stamp>?",
                    (time.time() - 86400,),
                ).fetchone()[0],
                "ai_stats": intelligence.stats(db),
                "ai_unreported": db.execute(
                    "SELECT count(*) FROM ai_calls WHERE tokens=0 AND month=?",
                    (datetime.now(UTC).strftime("%Y-%m"),),
                ).fetchone()[0],
                "settings": cfg.model_dump(mode="json"),
                "settings_digest": self.settings_digest(cfg),
                "mobile_version": 1,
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
                "inventory": stock,
                "inventory_more": len(batch) > size,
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
                **models.list_models(db, data_scope),
                "active": models.scoped_active(db, data_scope),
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
            db.execute("BEGIN")
            personal = data_scope == "personal"
            cfg = self.settings(db)
            acct = finance.balance(db) if personal else None
            inv = inventory.analyze_inventory(db, cfg) if personal else None
            errs = learning.prediction_errors(db, data_scope=data_scope)
            decs = learning.list_decisions(db, data_scope=data_scope, limit=50)
            mod_info = models.list_models(db, data_scope)
            diag = models.detect_diagnostics(db, data_scope=data_scope)

            # Capital evolution from journal.
            evolution = [
                dict(r)
                for r in db.execute(
                    "SELECT stamp, kind, available, initial, delta FROM journal ORDER BY seq DESC LIMIT 200"
                )
            ]

            evolution.reverse()
            if not personal:
                evolution = []
            # Category and platform profitability from closed personal outcomes.
            by_cat: dict[str, dict] = {}
            by_plat: dict[str, dict] = {}
            days_list = []
            for d in db.execute(
                """SELECT d.category, d.platform, o.net_profit, o.actual_buy_price,
                          o.actual_costs, o.actual_repairs, o.actual_days
                   FROM decisions d
                   JOIN outcomes o ON o.decision_id = d.decision_id
                   WHERE d.data_scope = ? AND o.status = 'closed' AND o.net_profit IS NOT NULL""",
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

            basis = db.execute(
                "SELECT sum(cost) FROM inventory WHERE sold IS NOT NULL"
            ).fetchone()[0]
            realized_roi = (
                round(acct["profit"] / basis, 4) if basis and personal else None
            )
            avg_sale_days = (
                round(sum(days_list) / len(days_list), 1) if days_list else None
            )

            emerging = []
            if personal:
                items = self.live_items(db)
                values = catalog.analyze(db, items, cfg, cash=acct["available"])
                emerging = [
                    m
                    for m in discovery.classify_markets(items, values, db)
                    if m["origin"] == "observado"
                ][:20]

            return {
                "data_scope": data_scope,
                "ledger_model": calibration.report(db) if personal else None,
                "source": "declaraciones importadas, separadas del libro",
                "account": acct,
                "realized_roi": realized_roi,
                "avg_sale_days": avg_sale_days,
                "capital_evolution": evolution,
                "inventory_summary": inv["summary"] if personal else None,
                "by_category": by_cat,
                "by_platform": by_plat,
                "prediction_errors": errs,
                "models": {
                    "active": models.scoped_active(db, data_scope),
                    "versions_count": len(mod_info["versions"]),
                    "diagnostics": diag,
                },
                "emerging_markets": emerging,
                "recent_recommendations": decs[:20],
            }

    def capital_scenarios(self, capitals: tuple[int, ...] | None = None) -> dict:
        """Read-only multi-capital scenario analysis without modifying real balance."""
        tiers = capitals or capital.STANDARD_SCENARIOS_CENTS
        with self.connection() as db:
            acct = finance.balance(db)
        results = self.scenarios(None, tiers=tiers)
        return {
            "real_balance_unchanged": True,
            "current_available": acct["available"],
            "current_initial": acct["initial"],
            "scenarios": [
                {
                    "capital": r["cash"],
                    "guaranteed_growth": False,
                    "portfolios": r["portfolios"],
                }
                for r in results
            ],
        }

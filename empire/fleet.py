"""Isolate complete feeds and positive-only Browse observations."""

import asyncio
import time
from datetime import UTC, datetime

from . import discovery, finance, observation, pagination
from .ebay import Unavailable


class Snapshot(list):
    def __init__(self, items, complete, *, query=None, partial=False):
        super().__init__(items)
        self.complete = complete
        self.sale_sources = items
        self.query = query
        self.partial = partial


class Fleet:
    def __init__(self, store, files, browse=None):
        self.store = store
        self.files = files
        self.browse = browse
        self.wallapop = getattr(browse, "platform", None) == "wallapop"
        self.live_name = "wallapop_live" if self.wallapop else "browse"
        self.errors = []
        self.skipped = False

    def schedule(self):
        with self.store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            cfg = self.store.settings(db)
            now = time.time()
            cash = finance.balance(db)["available"]
            if not self.browse:
                return cfg, cash, None
            db.execute("DELETE FROM browse_calls WHERE stamp<?", (now - 86400 * 2,))
            recent = db.execute(
                "SELECT count(*),coalesce(max(stamp),0) FROM browse_calls WHERE stamp>? "
                "AND (query LIKE 'wp:%')=?",
                (now - 86400, self.wallapop),
            ).fetchone()
            status = db.execute(
                "SELECT next_try FROM connectors WHERE name=?", (self.live_name,)
            ).fetchone()
            if (
                recent[0] >= cfg.browse_daily
                or recent[1] + cfg.browse_interval > now
                or (status and status[0] > now)
            ):
                return cfg, cash, None
            mode = "sandbox" if self.browse.sandbox else "production"
            pool = discovery.plan(
                cfg, self.store.discovered(db, cfg), mode,
                "wallapop" if self.wallapop else "ebay",
            )
            last = dict(
                db.execute("SELECT query,max(stamp) FROM browse_calls GROUP BY query")
            )
            tick = db.execute(
                "SELECT coalesce(max(seq),0) FROM browse_calls"
            ).fetchone()[0]
            bonuses = {
                r["query"]: pagination.priority(r)
                for r in db.execute(
                    "SELECT query,demand,roi,hits,runs,cursor,capped FROM browse_progress"
                )
            }
            recent_jobs = [
                r[0]
                for r in db.execute(
                    "SELECT query FROM browse_calls ORDER BY seq DESC LIMIT 2"
                )
            ]
            job = discovery.select(
                pool, last, now, tick, cfg.exploration, bonuses, recent_jobs
            )
            if job:
                self.offset = pagination.resume(
                    db, job, self.browse.signature(job, cfg, cash), cfg, now
                )
                db.execute(
                    "INSERT INTO browse_calls(query,stamp,experimental,term) VALUES(?,?,?,?)",
                    (
                        discovery.key(job),
                        now,
                        job.experimental,
                        job.term or job.category_id,
                    ),
                )
            return cfg, cash, job

    def log(self, name, elapsed, n, error, delay, partial):
        with self.store.connection() as db:
            if self.store.observing:
                observation.count(
                    db,
                    {
                        name + " intentos": 1,
                        name + " errores": bool(error),
                        name + " parciales": partial,
                    },
                )
            db.execute(
                """INSERT INTO connectors(name,calls,failures,items,ms,error,stamp,next_try,partial)
                VALUES(?,1,?,?,?,?,?,?,?) ON CONFLICT(name) DO UPDATE SET calls=calls+1,
                failures=failures+excluded.failures,items=excluded.items,ms=excluded.ms,
                error=excluded.error,stamp=excluded.stamp,next_try=excluded.next_try,partial=excluded.partial""",
                (
                    name,
                    int(bool(error)),
                    n,
                    elapsed,
                    error,
                    datetime.now(UTC).isoformat(),
                    time.time() + delay,
                    partial,
                ),
            )

    async def fetch(self):
        self.errors = []
        cfg, cash, job = await asyncio.to_thread(self.schedule)

        page = None

        async def run(name, source):
            nonlocal page
            start = time.monotonic()
            error = None
            delay = 0
            items = []
            partial = False
            try:
                async with asyncio.timeout(90 if name == "browse" else 15):
                    if name == "browse":
                        items, page = await self.browse.page(
                            job, cfg, cash, self.offset
                        )
                        partial = page["partial"]
                    else:
                        items = await source.fetch()
                        if len({i.external_id for i in items}) != len(items):
                            raise ValueError("Duplicados en origen")
                        await asyncio.to_thread(self.store.validate_export, items)
            except Unavailable as e:
                error, delay = e.reason, e.wait
            except (TimeoutError, ConnectionError):
                error = "red"
            except Exception:
                error = "datos de origen"
            await asyncio.to_thread(
                self.log,
                self.live_name if name == "browse" else name,
                round((time.monotonic() - start) * 1000),
                len(items) if not error else 0,
                error,
                delay,
                partial,
            )
            return name, items, error, partial

        tasks = [run(k, v) for k, v in self.files.items()]
        if job:
            tasks.append(run("browse", self.browse))
        self.skipped = not tasks
        results = await asyncio.gather(*tasks)
        merged = {}
        sale_sources = []
        complete = set()
        query = None
        partial = False
        for name, rows, error, truncated in results:
            if error:
                self.errors.append(name + " · " + error)
                continue
            if name == "browse":
                query = job
                partial = truncated
            else:
                complete.add(name)
                sale_sources.extend(rows)
            for item in rows:
                old = merged.get(item.external_id)
                if old is None or item.updated > old.updated:
                    merged[item.external_id] = item
        snapshot = Snapshot(
            sorted(merged.values(), key=lambda i: i.created, reverse=True),
            complete,
            query=query,
            partial=partial,
        )
        snapshot.overlap = sum(
            len(rows) for _, rows, error, _ in results if not error
        ) - len(merged)
        snapshot.page = page
        snapshot.sale_sources = sale_sources
        return snapshot

"""A separate, permanently non-trading book. Elapsed days, not simulated dates."""

import json
import os
import shutil
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from .domain import State

DAY = 86400
BOOT = time.time()
CPU = time.process_time()


def protect(store):
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if (
            db.execute("SELECT 1 FROM journal LIMIT 1").fetchone()
            or db.execute(
                "SELECT 1 FROM listings WHERE json_extract(body,'$.origin')!='observado' LIMIT 1"
            ).fetchone()
        ):
            raise ValueError("Se necesita un libro de observación separado")
        db.execute(
            "CREATE TABLE IF NOT EXISTS observation_trial(id INTEGER PRIMARY KEY CHECK(id=1),start REAL)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS observation_counts(day INTEGER,name TEXT,n INTEGER,PRIMARY KEY(day,name))"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS observation_notes(item TEXT,kind TEXT,evidence TEXT,stamp REAL,PRIMARY KEY(item,kind))"
        )
        db.execute("""CREATE TRIGGER IF NOT EXISTS no_trades BEFORE INSERT ON journal
                    BEGIN SELECT RAISE(ABORT,'Solo observación'); END""")
        db.execute("INSERT OR IGNORE INTO observation_trial VALUES(1,NULL)")
    store.observing = True


def begin(store):
    with store.connection() as db:
        if not db.execute(
            "UPDATE observation_trial SET start=? WHERE start IS NULL", (time.time(),)
        ).rowcount:
            raise ValueError("El periodo ya comenzó")


def note(store, path):
    row = json.loads(path.read_text(encoding="utf-8-sig"))
    kind = row["resultado"]
    evidence = row["referencia"]
    if (
        kind not in {"venta probable", "retirado", "desaparecido", "desconocido"}
        or not isinstance(evidence, str)
        or not 1 <= len(evidence.strip()) <= 180
    ):
        raise ValueError("Resultado o referencia incorrectos")
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM listings WHERE id=?", (row["id"],)).fetchone():
            raise ValueError("Anuncio desconocido")
        db.execute(
            "INSERT INTO observation_notes VALUES(?,?,?,?)",
            (row["id"], kind, evidence, time.time()),
        )


def count(db, values):
    start = db.execute("SELECT start FROM observation_trial").fetchone()[0]
    if start is None:
        return
    day = int((time.time() - start) // DAY)
    if 0 <= day < 7:
        db.executemany(
            "INSERT INTO observation_counts VALUES(?,?,?) ON CONFLICT(day,name) DO UPDATE SET n=n+excluded.n",
            [(day, k, int(v)) for k, v in values.items()],
        )


def record(db, received, present, previous, values, new_alerts, overlap):
    totals = Counter(
        {
            "procesados": len(received.keys() & present),
            "predicciones": len(new_alerts),
            "duplicados de origen": overlap,
        }
    )
    for key, item in received.items():
        old = previous.get(key)
        if key not in present:
            totals["desaparecidos sin confirmar"] += 1
            continue
        if old == item:
            totals["repetidos sin cambios"] += 1
        if (
            item.state == State.SOLD
            and item.sold_at
            and item.sale_price
            and (not old or old.state != State.SOLD)
        ):
            totals["ventas confirmadas con precio y fecha"] += 1
        v = values[key]
        if v["opportunity"]:
            totals["detecciones elegibles"] += 1
        else:
            reason = (
                "duplicado"
                if v["duplicate"]
                else "estado"
                if item.state != State.AVAILABLE
                else "riesgo"
                if v["risk"]
                else "rango o presupuesto"
                if not v["in_range"]
                else "evidencia"
                if v["missing"]
                else "criterios comerciales"
            )
            totals["exclusiones por " + reason] += 1
    count(db, totals)


def iso(t):
    return datetime.fromtimestamp(t, UTC).isoformat()


def report(store):
    with store.connection() as db:
        db.execute("BEGIN")
        start = db.execute("SELECT start FROM observation_trial").fetchone()[0]
        if start is None:
            return {"estado": "Pendiente de inicio", "dias": []}
        now = time.time()
        days = []
        for i in range(7):
            a = start + DAY * i
            if a > now:
                break
            b = min(now, a + DAY)
            data = dict(
                db.execute("SELECT name,n FROM observation_counts WHERE day=?", (i,))
            )
            for key, query in (
                (
                    "avisos generados",
                    "SELECT count(*) FROM notice WHERE stamp>=? AND stamp<?",
                ),
                (
                    "Telegram aceptados",
                    "SELECT count(*) FROM outbox WHERE accepted>=? AND accepted<?",
                ),
                (
                    "solicitudes IA lógicas",
                    "SELECT count(*) FROM ai_calls WHERE stamp>=? AND stamp<?",
                ),
                (
                    "llamadas Browse reservadas",
                    "SELECT count(*) FROM browse_calls WHERE stamp>=? AND stamp<?",
                ),
                (
                    "anotaciones",
                    "SELECT count(*) FROM observation_notes WHERE stamp>=? AND stamp<?",
                ),
            ):
                data[key] = db.execute(query, (a, b)).fetchone()[0]
            if has_providers(db):
                calls, tokens, cents = db.execute(
                    "SELECT count(*),coalesce(sum(tokens),0),coalesce(sum(cents),0) FROM provider_calls WHERE stamp>=? AND stamp<?",
                    (a, b),
                ).fetchone()
                data.update(
                    {
                        "intentos IA": calls,
                        "tokens declarados": tokens,
                        "reserva en céntimos": cents,
                    }
                )
            reasons = dict(
                db.execute(
                    "SELECT reason,count(*) FROM reviews WHERE kind='discard' AND stamp>=? AND stamp<? GROUP BY reason",
                    (iso(a), iso(b)),
                )
            )
            days.append(
                {
                    "día": i + 1,
                    "hasta": iso(b),
                    "con ciclos": bool(data.get("ciclos")),
                    "métricas": data,
                    "descartes manuales": reasons,
                }
            )
        summary = Counter()
        for d in days:
            summary.update(d["métricas"])
        return {
            "estado": "Periodo transcurrido" if now >= start + 7 * DAY else "En curso",
            "desde": iso(start),
            "dias": days,
            "acumulado": dict(summary),
        }


def has_providers(db):
    return (
        db.execute("SELECT 1 FROM sqlite_master WHERE name='provider_calls'").fetchone()
        is not None
    )


def resources(path):
    rss = None
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            class Counters(ctypes.Structure):
                _fields_ = [
                    ("size", wintypes.DWORD),
                    ("faults", wintypes.DWORD),
                    ("peak", ctypes.c_size_t),
                    ("rss", ctypes.c_size_t),
                    ("rest", ctypes.c_size_t * 6),
                ]

            stats = Counters()
            if ctypes.windll.psapi.GetProcessMemoryInfo(
                ctypes.windll.kernel32.GetCurrentProcess(),
                ctypes.byref(stats),
                ctypes.sizeof(stats),
            ):
                rss = stats.rss
        elif Path("/proc/self/statm").exists():
            rss = int(Path("/proc/self/statm").read_text().split()[1]) * os.sysconf(
                "SC_PAGE_SIZE"
            )
    except (OSError, ValueError, AttributeError, IndexError):
        pass
    return {
        "startup": iso(BOOT),
        "cpu": round(100 * (time.process_time() - CPU) / max(1, time.time() - BOOT), 2),
        "rss": rss,
        "free": shutil.disk_usage(path.parent).free,
    }


def diagnostic(store):
    info = resources(store.path)
    with store.connection() as db:
        info["cache_bytes"] = db.execute(
            "SELECT coalesce(sum(length(cast(body AS BLOB))),0) FROM ai_cache"
        ).fetchone()[0]
        info["incomplete"] = db.execute(
            "SELECT count(DISTINCT a.digest) FROM ai_calls a WHERE a.stamp>? AND a.status!='ok' AND NOT EXISTS(SELECT 1 FROM ai_cache c WHERE c.digest=a.digest)",
            (time.time() - 86400,),
        ).fetchone()[0]
        info["providers"] = []
        if has_providers(db):
            info["providers"] = [
                dict(row)
                for row in db.execute(
                    """SELECT provider,count(*) calls,sum(tokens) tokens,sum(cents) cents,sum(state!='ok') errors,max(stamp) last,
           (SELECT state FROM provider_calls p WHERE p.provider=c.provider ORDER BY seq DESC LIMIT 1) state FROM provider_calls c WHERE stamp>? GROUP BY provider""",
                    (time.time() - 86400,),
                )
            ]
        info["pending"] = db.execute(
            "SELECT count(*) FROM outbox WHERE status='pending'"
        ).fetchone()[0]
        info["last_sync"] = db.execute("SELECT last_success FROM service").fetchone()[0]
        info["observation"] = store.observing
        if store.observing:
            info["start"] = db.execute(
                "SELECT start FROM observation_trial"
            ).fetchone()[0]
            file = store.path.parent / "backup-status.json"
            if file.exists():
                info["backup"] = json.loads(file.read_text())
    return info

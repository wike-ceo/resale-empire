"""Browse coverage is a rolling sample. Never infer absence across offset pages."""

import json
import time

from .discovery import key


def priority(r):
    """Bounded bonus measured in search intervals. Waiting time is unbounded."""
    if not r:
        return 0
    return (
        min(r["demand"] / 10, 1)
        + min(r["roi"] / 50, 1)
        + min(r["hits"] / max(1, r["runs"]), 1)
        + (1 if r["cursor"] else 0.5 if r["capped"] else 0)
    )


def resume(db, job, signature, cfg, now):
    row = db.execute(
        "SELECT * FROM browse_progress WHERE query=?", (key(job),)
    ).fetchone()
    if (
        not row
        or signature != row["signature"]
        or now - row["started"] > 86400
        or row["cursor"] >= cfg.browse_pages * (40 if job.platform == "wallapop" else 50)
    ):
        return 0
    return row["cursor"]


def record(db, job, page, values, new_alerts):
    q = key(job)
    last = db.execute("SELECT * FROM browse_progress WHERE query=?", (q,)).fetchone()
    now = time.time()
    previous = last if page["offset"] else None
    ids = set(page["ids"])
    seen = set(json.loads(previous["seen"])) if previous else set()
    more = page["more"]
    stalled = bool(previous and not ids - seen)
    seen.update(ids)
    current = [values[k] for k in ids if k in values]
    hits = len(new_alerts & ids)
    demand = max((v["comparable_count"] for v in current), default=0)
    roi = max([0] + [v["roi"] for v in current if v["opportunity"]])
    step = page.get("step", 50)
    cursor = page["offset"] + step if more else 0
    capped = cursor >= page["limit"] or stalled or page.get("short_page", False)
    db.execute(
        """INSERT OR REPLACE INTO browse_progress
        (query,term,signature,cursor,total,started,seen,partial,runs,hits,demand,roi,last_page,updated,capped)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            q,
            job.term or job.category_id,
            page["signature"],
            0 if capped else cursor,
            page["total"],
            previous["started"] if previous else now,
            json.dumps(sorted(seen)),
            page["partial"],
            1 + (last["runs"] if last else 0),
            hits + (last["hits"] if last else 0),
            demand,
            roi,
            page["offset"] // step + 1,
            now,
            capped,
        ),
    )


def summary(db):
    result = []
    for r in db.execute("""SELECT query,term,cursor,total,json_array_length(seen) AS unique_items,
        partial,runs,hits,demand,roi,last_page,updated,capped FROM browse_progress ORDER BY updated DESC LIMIT 100"""):
        result.append(
            dict(r)
            | {
                "sample_fraction": round(min(1, r["unique_items"] / r["total"]), 3)
                if r["total"]
                else None,
                "bonus": round(priority(r), 2),
            }
        )
    return result

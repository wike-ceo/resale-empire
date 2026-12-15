"""Auditable out-of-time validation. No training on current catalog snapshots."""

import argparse
import json
import sqlite3
from bisect import bisect_left
from collections import Counter, defaultdict
from contextlib import closing
from datetime import UTC, datetime
from statistics import mean

from .cohorts import cohorts
from .survival import HORIZONS, estimate


def metrics(rows):
    if not rows:
        return None
    bins = defaultdict(list)
    for p, y, _ in rows:
        bins[min(4, int(p * 5))].append((p, y))
    calibration = [
        {
            "bin": k,
            "count": len(v),
            "predicted": mean(p for p, _ in v),
            "observed": mean(y for _, y in v),
        }
        for k, v in sorted(bins.items())
    ]
    return {
        "evaluated": len(rows),
        "brier": mean((p - y) ** 2 for p, y, _ in rows),
        "mae": mean(abs(p - y) for p, y, _ in rows),
        "baseline_brier": mean((base - y) ** 2 for _, y, base in rows),
        "no_sale_brier": mean(y * y for _, y, _ in rows),
        "calibration": calibration,
        "ece": sum(
            abs(c["predicted"] - c["observed"]) * c["count"] for c in calibration
        )
        / len(rows),
    }


def censor_survival(train):
    """G(t-) from the training set only, treating losses to follow-up as events."""
    ends = Counter(r.days for r in train)
    losses = Counter(r.days for r in train if not r.sold)
    times = sorted(ends)
    at_risk = len(train)
    curve = [1.0]
    for t in times:
        curve.append(curve[-1] * (1 - losses[t] / at_risk))
        at_risk -= ends[t]
    return lambda t: curve[bisect_left(times, t)]


def evaluate(db, cutoff, end, origin="observado"):
    if not cutoff < end <= datetime.now(UTC).timestamp():
        raise ValueError("Fechas inválidas")
    train = cohorts(db, cutoff)
    test = cohorts(db, end, after=cutoff)
    fits = {k: estimate(v) for k, v in train.items() if k[0] == origin}
    survival = {k: censor_survival(train[k]) for k in fits}
    report = {
        "origin": origin,
        "cutoff": cutoff,
        "end": end,
        "train": sum(f["units"] for f in fits.values()),
        "test": sum(len(v) for k, v in test.items() if k[0] == origin),
        "horizons": {},
    }
    errors = [
        abs(r.days - fits[key]["median"])
        for key, follow in test.items()
        if key in fits and fits[key]["median"] is not None
        for r in follow
        if r.sold
    ]
    report["median_time_sold_only"] = {
        "n": len(errors),
        "mae_days": mean(errors) if errors else None,
    }
    for day in HORIZONS:
        rows = []
        censored = unsupported = 0
        weighted_error = weighted_baseline = 0.0
        weight_ok = True
        for key, follow in test.items():
            if key[0] != origin:
                continue
            point = fits[key]["horizons"][str(day)] if key in fits else None
            if not point:
                unsupported += len(follow)
                continue
            # Naive lower baseline treats every early censor as unsold.
            baseline = sum(r.sold and r.days <= day for r in train[key]) / len(
                train[key]
            )
            for r in follow:
                if not r.sold and r.days < day:
                    censored += 1
                else:
                    actual = int(r.sold and r.days <= day)
                    rows.append((point["probability"], actual, baseline))
                    g = survival[key](min(day, r.days))
                    if g < 0.05:
                        weight_ok = False
                    else:
                        weighted_error += (point["probability"] - actual) ** 2 / g
                        weighted_baseline += (baseline - actual) ** 2 / g
        report["horizons"][str(day)] = {
            "metrics": metrics(rows),
            "ipcw_brier": weighted_error / (len(rows) + censored)
            if weight_ok and rows
            else None,
            "ipcw_baseline_brier": weighted_baseline / (len(rows) + censored)
            if weight_ok and rows
            else None,
            "early_censors": censored,
            "unsupported": unsupported,
        }
    return report


def instant(s):
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        raise argparse.ArgumentTypeError("Falta zona horaria")
    return dt.timestamp()


def main():
    from pathlib import Path

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, required=True)
    p.add_argument("--cutoff", type=instant, required=True)
    p.add_argument("--end", type=instant, required=True)
    p.add_argument("--origin", choices=["sintético", "observado"], default="observado")
    a = p.parse_args()
    if not a.db.is_file():
        p.error("Base inexistente")
    with closing(sqlite3.connect(a.db.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        print(
            json.dumps(
                evaluate(db, a.cutoff, a.end, a.origin), indent=2, ensure_ascii=False
            )
        )


if __name__ == "__main__":
    main()

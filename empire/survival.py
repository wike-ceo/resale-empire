"""Time from first confirmed offer to verified sale. Time is in fractional days."""

from collections import Counter
from dataclasses import dataclass
from math import exp, log, sqrt

HORIZONS = (1, 3, 7, 14, 30)
MIN_UNITS = 12
MIN_EVENTS = 5
MIN_RISK = 5


@dataclass(frozen=True)
class Followup:
    days: float
    sold: bool
    asking: int


def conditional(cohort, age):
    """Residual lifetime at a confirmed follow-up landmark, excluding the focal censor."""
    return estimate(
        [Followup(r.days - age, r.sold, r.asking) for r in cohort if r.days > age]
    )


def estimate(cohort):
    """Kaplan–Meier with pointwise log-log Greenwood bands and support gates."""
    n = len(cohort)
    events = Counter(r.days for r in cohort if r.sold)
    ends = Counter(r.days for r in cohort)
    sales = sum(events.values())
    result = {
        "units": n,
        "events": sales,
        "censored": n - sales,
        "median": None,
        "median_low": None,
        "median_high": None,
        "horizons": {str(d): None for d in HORIZONS},
        "reason": None,
    }
    if n < MIN_UNITS or sales < MIN_EVENTS or sales == n:
        result["reason"] = (
            "Se requieren 12 unidades, 5 ventas verificadas y seguimiento de unidades sin venta"
        )
        return result
    at_risk = n
    survival = 1.0
    variance = 0.0
    point = None
    for t in sorted(set(ends) | set(HORIZONS)):
        if at_risk < MIN_RISK:
            break
        count = events[t]
        if count:
            if at_risk == count:
                break  # degenerate tail, Greenwood undefined
            survival *= 1 - count / at_risk
            variance += count / (at_risk * (at_risk - count))
            z = 1.96 * sqrt(variance) / abs(log(survival))
            mid = log(-log(survival))
            point = {
                "probability": round(1 - survival, 6),
                "low": round(1 - exp(-exp(mid - z)), 6),
                "high": round(1 - exp(-exp(mid + z)), 6),
            }
            for name, k in (
                ("median", "probability"),
                ("median_low", "high"),
                ("median_high", "low"),
            ):
                if result[name] is None and point[k] >= 0.5:
                    result[name] = round(t, 3)
        if t in HORIZONS and point is not None:
            result["horizons"][str(int(t))] = point | {"at_risk": at_risk}
        at_risk -= ends[t]
    if not any(result["horizons"].values()):
        result["reason"] = "Sin horizonte con ventas y seguimiento suficientes"
    return result

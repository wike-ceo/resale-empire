"""Reproducible, generated workloads on disposable storage."""

import random
import statistics
import tempfile
import time
from pathlib import Path

from empire.adapters import Fixtures
from empire.domain import Settings
from empire.portfolio import allocate
from empire.storage import Store
from tests.test_engine import DEMO
from tests.test_prediction import PortfolioTests


def edge_case():
    options = [PortfolioTests.offer(str(i), 100, 100) for i in range(12)] + [
        PortfolioTests.offer("z", 800, 790, "other")
    ]
    return [
        allocate(options, 1300, Settings(), exact=exact)["utility"]
        for exact in (False, True)
    ]


def compare(count=50):
    rng = random.Random(47485)  # noqa: S311 - fixed synthetic workload
    gaps = []
    approximate = 0
    for _ in range(count):
        options = [
            PortfolioTests.offer(
                str(i),
                rng.randint(300, 3000),
                rng.randint(250, 2200),
                str(rng.randrange(5)),
            )
            for i in range(14)
        ]
        cfg = Settings(reserve=500, category_limit=6000, hurdle_bps=100)
        best = allocate(options, 13000, cfg, exact=True)
        actual = allocate(options, 13000, cfg)
        assert best["utility"] >= actual["utility"] and actual["cost"] <= 12500
        approximate += int(actual["approximate"])
        gaps.append(100 * (best["utility"] - actual["utility"]) / best["utility"])
    print(
        f"Sintético · {count} lotes de 14, {approximate} podas, {gaps.count(0.0)} óptimos, brecha media {statistics.mean(gaps):.4f} %, peor {max(gaps):.4f} %"
    )


def sustained(path, cycles=30, size=400):
    store = Store(path)
    template = Fixtures(DEMO)._read()[0]
    items = [
        template.model_copy(
            update={"external_id": f"test{i}", "sales": [], "model": f"modelo{i}"}
        )
        for i in range(size)
    ]
    elapsed = []
    for cycle in range(cycles):
        start = time.perf_counter()
        if cycle == cycles // 2:
            store = Store(path)
        store.ingest(items)
        data = store.dashboard()
        elapsed.append(time.perf_counter() - start)
        assert (
            data["total"] == size
            and data["capital"]["revision"] == 0
            and not data["alerts"]
        )
    with store.connection() as db:
        n = db.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
        assert (
            n == size * cycles
            and db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        )
    print(
        f"Sintético · {cycles} ciclos de {size}, {n} observaciones, ingestión + panel mediana {statistics.median(elapsed):.4f} s, p95 inclusivo {statistics.quantiles(elapsed, n=100, method='inclusive')[94]:.4f} s"
    )


if __name__ == "__main__":
    compare()
    print("Diversificación tardía · aproximación y óptimo", edge_case())
    with tempfile.TemporaryDirectory() as temp:
        sustained(Path(temp) / "load.db")

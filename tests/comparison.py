"""Common workload. Run the same script via stdin in each clean revision."""

import json
import resource
import tempfile
import time
import tracemalloc
from pathlib import Path
from statistics import median, quantiles

from empire.adapters import Fixtures
from empire.domain import Settings
from empire.finance import Movement
from empire.portfolio import allocate
from empire.storage import Store
from tests.test_engine import DEMO
from tests.test_prediction import PortfolioTests


def measure():
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "bench.db"
        store = Store(path)
        fixture = Fixtures(DEMO)._read()[0]
        rows = [
            fixture.model_copy(
                update={"external_id": f"id{i}", "model": f"M{i}", "sales": []}
            )
            for i in range(400)
        ]
        durations = []
        for i in range(30):
            start = time.perf_counter()
            if i == 15:
                store = Store(path)
            store.ingest(rows)
            assert store.dashboard()["total"] == 400
            durations.append(time.perf_counter() - start)
        result = {
            "cycle_median_ms": round(1000 * median(durations), 2),
            "p95_ms": round(
                1000 * quantiles(durations, n=100, method="inclusive")[94], 2
            ),
            "sqlite_bytes": path.stat().st_size,
            "maxrss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        }
        options = [PortfolioTests.offer(str(i), 100, 100) for i in range(12)] + [
            PortfolioTests.offer("z", 800, 790, "other")
        ]
        tracemalloc.start()
        result["beam"] = allocate(options, 1300, Settings())["utility"]
        tracemalloc.reset_peak()
        if Path("empire/capital.py").exists():
            from empire.capital import exact_allocate

            exact = exact_allocate(options, 1300, Settings())
        else:
            exact = allocate(options, 1300, Settings(), exact=True)
        result.update(
            exact=exact["utility"], peak_solver_bytes=tracemalloc.get_traced_memory()[1]
        )
        tracemalloc.stop()
        store.ingest([fixture])
        report = store.dashboard()
        with store.connection() as db:
            result["observations_total"] = db.execute(
                "SELECT COUNT(*) FROM observations"
            ).fetchone()[0]
        result["snapshot"] = bool(report["alerts"][0].get("original"))
        store.movement(
            Movement(
                request_id="manual",
                revision=0,
                action={"kind": "buy", "item": "manual", "amount": 10000},
            )
        )
        if hasattr(store, "inventory_analysis"):
            result["unknown_potential"] = store.inventory_analysis()["items"][0][
                "potential_profit"
            ]
        else:
            result["unknown_potential"] = store.dashboard()["inventory"][0]["potential"]
        if Path("empire/simulator.py").exists():
            from empire.simulator import (
                SimEvent,
                SimulationConfig,
                simulate_chronological,
            )

            e = SimEvent(
                event_id="example",
                observed_at="2025-01-01T00:00:00Z",
                available_at="2025-01-01T00:00:00Z",
                actual_days=10,
                actual_resale=15000,
                buy_cost=10000,
                estimated_resale=15000,
                fill_probability=1.0,
                sale_probability=1.0,
            )
            result["closed_before_day_10"] = simulate_chronological(
                [e], SimulationConfig(), as_of="2025-01-02T00:00:00Z"
            )["closed_trades"]
        else:
            from empire.simulation import Replay, replay
            from tests.test_strategies import history

            data = history()
            data["events"] = data["events"][:2]
            result["closed_before_day_10"] = replay(
                Replay.model_validate(data), False, True
            )["sold"]
        print(json.dumps(result))


if __name__ == "__main__":
    measure()

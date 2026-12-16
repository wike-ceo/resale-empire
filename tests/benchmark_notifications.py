"""Accelerated local scan workload and wake-up latency to an in-process sink."""

import asyncio
import statistics
import tempfile
import time
from pathlib import Path

from empire.adapters import Fixtures
from empire.monitor import Monitor
from empire.storage import Store
from tests.test_engine import DEMO


class Sink:
    def __init__(self):
        self.arrival = asyncio.Event()
        self.stamp = None

    async def send(self, *_):
        self.stamp = time.monotonic()
        self.arrival.set()
        return 42


async def measure():
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        durations = []
        source = Fixtures(DEMO)
        for i in range(30):
            store = Store(path / str(i))
            sink = Sink()
            monitor = Monitor(store, source, sink)
            monitor.worker = asyncio.create_task(monitor.delivery_worker())
            try:
                start = time.monotonic()
                await monitor.scan()
                await asyncio.wait_for(sink.arrival.wait(), 5)
                durations.append(1000 * (sink.stamp - start))
                async with monitor.delivery_lock:
                    assert store.dashboard()["queue"] == {"sent": 1}
            finally:
                monitor.worker.cancel()
                await asyncio.gather(monitor.worker, return_exceptions=True)
        print(
            f"30 arranques locales, consulta a receptor simulado, ms mediana {statistics.median(durations):.2f}, p95 {statistics.quantiles(durations, n=100, method='inclusive')[94]:.2f}"
        )
        db = path / "long.db"
        store = Store(db)
        fixture = source._read()
        start = time.monotonic()
        for i in range(1440):
            if i % 240 == 0:
                store = Store(db)
            store.ingest(fixture)
            if i % 60 == 0:
                assert store.dashboard()["alert_count"] == 1
        elapsed = time.monotonic() - start
        with store.connection() as conn:
            assert (
                conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
                == 1440 * 7
            )
            assert conn.execute("SELECT COUNT(*) FROM notice").fetchone()[0] == 1
            assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        print(
            f"1440 ciclos acelerados, 10080 observaciones, 6 reaperturas, 1 aviso, {elapsed:.3f} s, SQLite {db.stat().st_size} bytes"
        )


if __name__ == "__main__":
    asyncio.run(measure())

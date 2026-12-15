"""Standalone, deterministic synthetic backtest. Never modifies an existing database."""

import argparse
import json
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from empire.adapters import Fixtures
from empire.backtest import evaluate
from empire.cohorts import append
from empire.domain import State
from empire.market import product
from empire.storage import Store
from empire.survival import Followup
from tests.test_engine import DEMO

BASE = datetime(2024, 1, 1, tzinfo=UTC)
CUTOFF = BASE + timedelta(days=60)
END = BASE + timedelta(days=130)


def sample():
    return [Followup(t, True, 21000) for t in (1, 1, 2, 3, 7, 10, 14, 15, 20, 25)] + [
        Followup(40, False, 21000)
    ] * 10


def synthetic(db, template=None):
    template = template or Fixtures(DEMO)._read()[0]
    for phase in (0, 1):
        for j, r in enumerate(sample() + [Followup(2, False, 21000)] * 4):
            start = BASE + timedelta(days=70 * phase)
            end = start + timedelta(days=r.days + phase)
            unit = template.model_copy(
                update={
                    "external_id": f"group{phase}_{j}",
                    "price": r.asking,
                    "created": start,
                    "updated": start,
                    "sales": [],
                }
            )
            append(db, unit, product(unit), start.timestamp(), "synthetic", strict=True)
            unit.updated = end
            if r.sold:
                unit.state = State.SOLD
                unit.sale_price = 21000
                unit.sold_at = end
            append(db, unit, product(unit), end.timestamp(), "synthetic", strict=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db", type=Path, help="Create a new, dedicated simulation database"
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        path = args.db or Path(temp) / "synthetic.sqlite3"
        path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        path.touch(mode=0o600, exist_ok=False)
        store = Store(path, initial_minimum=1000)
        with store.connection() as db:
            synthetic(db)
            result = evaluate(db, CUTOFF.timestamp(), END.timestamp(), "sintético")
        store.ingest(Fixtures(DEMO)._read())
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

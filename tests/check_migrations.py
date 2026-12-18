"""Run with two clean original exports, Astra then Neon. Disposable databases only."""

import subprocess
import sys
import tempfile
from pathlib import Path

from empire.maintenance import copy_database
from empire.storage import Store
from tests.test_capital import op

BUILD = """
from pathlib import Path
import sys
from empire.storage import Store
from empire.adapters import Fixtures
from tests.test_engine import DEMO
from tests.test_capital import op

s=Store(Path(sys.argv[1]))
s.queue_enabled=True
s.ingest(Fixtures(DEMO)._read())
s.movement(op(0,'buy',5000,'migrated'))
s.desired(True)
if sys.argv[2]!='neon':
    from empire.commercial import Decision
    s.decide(Decision(request='review',prediction=1,kind='accept',reason='prueba'))
else:
    from tests.test_phase4 import _make_decision
    s.record_decision(_make_decision(1))
"""


def check(source, variant):
    with tempfile.TemporaryDirectory() as folder:
        db = Path(folder) / "legacy.db"
        target = db.with_suffix(".copy")
        subprocess.run(
            [sys.executable, "-", str(db), variant],
            cwd=source,
            text=True,
            input=BUILD,
            check=True,
        )
        copy_database(db, target, restore=True)
        for version in (db, target):
            store = Store(version)
            assert store.desired() == (version == db)
            assert store.movement(op(0, "buy", 5000, "migrated"))["revision"] == 1
            reopened = Store(version)
            dash = reopened.dashboard()
            assert dash["capital"]["invested"] == 5000
            assert dash["alert_count"] == 1
            event = reopened.notices()["items"][0]
            assert event["opportunity"] == 1 and event["status"] == (
                "pending" if version == db else "cancelled"
            )
            if variant != "neon":
                assert dash["alerts"][0]["decisions"][0]["kind"] == "accept"
                assert dash["alerts"][0]["original"]
            else:
                assert dash["alerts"][0]["original"] is None
                assert (
                    reopened.performance()["prediction_errors"]["counts"]["bought_open"]
                    == 1
                )
            with reopened.connection() as conn:
                assert not conn.execute("PRAGMA foreign_key_check").fetchall()
                assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        print(
            variant,
            "OK · migración, restauración, reapertura, integridad, reintento de compra y predicciones",
        )


if __name__ == "__main__":
    check(sys.argv[1], "astra")
    check(sys.argv[2], "neon")
    if len(sys.argv) > 3:
        check(sys.argv[3], "integrada")

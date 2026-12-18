"""Regenerate the isolated Android showcase from disposable phase 6 fixtures."""

import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from empire import statement
from empire.storage import Store
from tests import visual


def build():
    products = visual.PRODUCTS.copy()
    products[0] = ("Gráfica RX 6600 • 8 GB", "Tarjetas gráficas", 8800, 15800)
    products[1] = ("Cafetera espresso Duo", "Electrodomésticos", 22200, 34500)
    products[8] = ("Placa base B550", "Componentes", 6500, 11000)
    with (
        tempfile.TemporaryDirectory() as tmp,
        patch.object(visual, "PRODUCTS", products),
    ):
        store = Store(Path(tmp) / "lab.db", initial_minimum=1000)
        rows = visual.market()
        visual.seed(store, rows)
        board = store.dashboard()
        board["health"] = {"running": False, "revision": 0}
        with store.connection() as db:
            ledger = statement.report(db, statement.Report(size=100))
        return {
            "board": board,
            "ledger": ledger,
            "feed": store.notices(before=2**63 - 1),
            "history": {r.external_id: store.history(r.external_id) for r in rows},
            "sales": {r.external_id: store.sales(r.external_id) for r in rows},
            "plans": store.scenarios(100000),
        }


if __name__ == "__main__":
    path = Path("android/app/src/main/assets/demo.json")
    path.write_text(
        json.dumps(build(), ensure_ascii=False, default=str, separators=(",", ":"))
    )

"""One transaction per complete source snapshot. One local monitor per database."""

import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

from security import notification_text

from .domain import Listing, Settings, State, evaluate

SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE config(id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL);
CREATE TABLE listings(id TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE observations(
 seq INTEGER PRIMARY KEY, id TEXT NOT NULL REFERENCES listings(id),
 observed TEXT NOT NULL, state TEXT NOT NULL, price INTEGER NOT NULL,
 sale_price INTEGER, favorites INTEGER, present INTEGER NOT NULL
);
CREATE INDEX timeline ON observations(id, seq);
CREATE TABLE opportunities(
 seq INTEGER PRIMARY KEY, id TEXT NOT NULL REFERENCES listings(id),
 price INTEGER NOT NULL, observed TEXT NOT NULL, title TEXT NOT NULL,
 cost INTEGER NOT NULL, estimate INTEGER NOT NULL, margin INTEGER NOT NULL,
 score INTEGER NOT NULL, UNIQUE(id, price)
);
PRAGMA user_version=1;
COMMIT;
"""


class Store:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self.connection() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                db.executescript(SCHEMA)
            elif version != 1:
                raise RuntimeError("Versión de esquema incompatible")
            db.execute(
                "INSERT OR IGNORE INTO config VALUES(1,?)",
                (Settings().model_dump_json(),),
            )

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path, timeout=3)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db

    @staticmethod
    def settings(db):
        return Settings.model_validate_json(
            db.execute("SELECT body FROM config").fetchone()[0]
        )

    def configure(self, cfg: Settings):
        with self.connection() as db:
            db.execute("UPDATE config SET body=?", (cfg.model_dump_json(),))

    def interval(self):
        with self.connection() as db:
            return self.settings(db).interval

    @staticmethod
    def items(db):
        return {
            key: Listing.model_validate_json(body)
            for key, body in db.execute("SELECT id,body FROM listings ORDER BY id")
        }

    def ingest(self, snapshot: list[Listing]) -> list[tuple[str, str]]:
        received = {item.external_id: item for item in snapshot}
        if len(received) != len(snapshot):
            raise ValueError("Identificador duplicado en origen")
        observed = datetime.now(UTC).isoformat()
        notifications = []
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            cfg = self.settings(db)
            previous = self.items(db)
            for key, old in previous.items():
                if key in received:
                    if received[key].updated < old.updated:
                        raise ValueError("Instantánea obsoleta")
                elif old.state in (State.AVAILABLE, State.RESERVED):
                    received[key] = old.model_copy(update={"state": State.UNKNOWN})
            present = {item.external_id for item in snapshot}
            for key, item in received.items():
                if item != previous.get(key):
                    db.execute(
                        "INSERT INTO listings VALUES(?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
                        (key, item.model_dump_json()),
                    )
                db.execute(
                    """INSERT INTO observations(id,observed,state,price,sale_price,favorites,present)
                            VALUES(?,?,?,?,?,?,?)""",
                    (
                        key,
                        observed,
                        item.state,
                        item.price,
                        item.sale_price,
                        item.favorites,
                        key in present,
                    ),
                )
                value = evaluate(item, cfg)
                if value["opportunity"]:
                    cursor = db.execute(
                        """INSERT INTO opportunities(id,price,observed,title,cost,estimate,margin,score)
                        VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(id,price) DO NOTHING""",
                        (
                            key,
                            item.price,
                            observed,
                            item.title,
                            value["cost"],
                            value["estimate"],
                            value["margin"],
                            value["score"],
                        ),
                    )
                    if cursor.rowcount:
                        notifications.append(
                            notification_text(
                                item.title,
                                f"Margen estimado {value['margin'] / 100:.2f} EUR",
                            )
                        )
        return notifications

    def dashboard(self):
        with self.connection() as db:
            db.execute("BEGIN")
            cfg = self.settings(db)
            rows = []
            for item in self.items(db).values():
                value = evaluate(item, cfg)
                if value["matches"]:
                    rows.append(
                        {
                            "item": item.model_dump(mode="json", exclude={"sales"}),
                            "value": value,
                        }
                    )
            rows.sort(
                key=lambda r: (r["value"]["opportunity"], r["value"]["score"]),
                reverse=True,
            )
            alerts = [
                dict(row)
                for row in db.execute(
                    "SELECT * FROM opportunities ORDER BY seq DESC LIMIT 50"
                )
            ]
            return {
                "settings": cfg.model_dump(mode="json"),
                "rows": rows,
                "alerts": alerts,
            }

    def history(self, key: str):
        with self.connection() as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT * FROM observations WHERE id=? ORDER BY seq DESC LIMIT 100",
                    (key,),
                )
            ]

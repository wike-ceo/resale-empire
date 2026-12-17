"""Owner-controlled destinations. Publish only verified snapshots."""

import hashlib
import json
import os
import shutil
import time
from datetime import UTC, datetime
from pathlib import Path

from .maintenance import copy_database


def checksum(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def write_json(path, value):
    temp = path.with_suffix(".writing")
    with temp.open("w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    temp.replace(path)


def backup(database, cfg, automatic=False):
    root = Path(cfg["backups"]) if cfg["backups"] else database.parent / "copias"
    if not cfg["backups"]:
        root.mkdir(mode=0o700, exist_ok=True)
    if not root.is_absolute() or not root.is_dir():
        raise OSError("Destino no disponible")
    prefix = "resale-" + cfg["book"] + "-"
    now = datetime.now(UTC)
    date = now.strftime("%Y%m%d")
    if automatic and any(root.glob(prefix + date + "-*.sha256")):
        return None
    if shutil.disk_usage(root).free < database.stat().st_size * 2 + 128 * 1024**2:
        raise OSError("Sin espacio")
    target = root / (prefix + now.strftime("%Y%m%d-%H%M%S%f") + ".sqlite3")
    copy_database(database, target)
    with target.open("rb+") as f:
        os.fsync(f.fileno())
    digest = checksum(target)
    target.with_suffix(".sha256").write_text(digest + "\n", encoding="ascii")
    write_json(
        database.parent / "backup-status.json",
        {"time": time.time(), "ok": True, "alternate": bool(cfg["backups"])},
    )
    copies = sorted(root.glob(prefix + "*.sqlite3"), reverse=True)
    for old in copies[7:]:
        side = old.with_suffix(".sha256")
        if (
            side.is_file()
            and len(old.name) == len(target.name)
            and not old.is_symlink()
            and checksum(old) == side.read_text().strip()
        ):
            old.unlink()
            side.unlink()
    return target


def ledger(path):
    import sqlite3
    from contextlib import closing

    from .finance import balance

    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA trusted_schema=OFF")
        digest = hashlib.sha256()
        for row in db.execute("SELECT * FROM journal ORDER BY seq"):
            digest.update(json.dumps(tuple(row), ensure_ascii=True).encode() + b"\n")
        return {
            "book": db.execute("SELECT book FROM mobile_schema").fetchone()[0],
            "journal": digest.hexdigest(),
            "capital": balance(db),
        }


def export(database, cfg, folder):
    """Fence before copying. A failed transfer stays fenced until explicit rollback."""
    gate = database.parent / "migrando"
    folder.mkdir(mode=0o700, parents=False, exist_ok=False)
    with gate.open("x") as f:
        f.write(cfg["book"])
        f.flush()
        os.fsync(f.fileno())
    target = folder / "resale.sqlite3"
    copy_database(database, target)
    meta = ledger(target)
    if meta["book"] != cfg["book"] or meta != ledger(database):
        raise ValueError("Libro incorrecto")
    target.with_suffix(".sha256").write_text(checksum(target), encoding="ascii")
    write_json(
        folder / "manifest.json",
        {"version": "1.2.0", "schema": 3, "private_host": cfg["private_host"], **meta},
    )
    return target


def restore(source, destination, meta=None):
    """Always stage separately. No replacement of any existing database."""
    from .storage import Store

    if destination.exists() or any(
        Path(str(destination) + ext).exists() for ext in ("-wal", "-journal", "-shm")
    ):
        raise FileExistsError("Conserva el libro anterior fuera de la ruta de destino")
    if (
        checksum(source)
        != source.with_suffix(".sha256").read_text(encoding="ascii").strip()
    ):
        raise ValueError("Huella distinta")
    before = ledger(source)
    if meta and any(meta[k] != v for k, v in before.items()):
        raise ValueError("Manifiesto distinto")
    staging = destination.with_suffix(".restoring")
    copy_database(source, staging, restore=True)
    if ledger(staging) != before:
        raise ValueError("Diario distinto")
    store = Store(staging)
    if not store.observing:
        raise ValueError("Destino reservado a observación")
    with store.connection() as db:
        db.execute("UPDATE account SET running=0")
        db.execute(
            "UPDATE outbox SET status='cancelled' WHERE status IN ('suspended','pending')"
        )
    os.link(staging, destination)
    staging.unlink()
    return before

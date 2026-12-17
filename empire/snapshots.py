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

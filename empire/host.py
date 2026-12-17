"""Private single-user installation. No secrets in command arguments."""

import asyncio
import contextlib
import json
import logging
import logging.handlers
import os
import re
import secrets
import shutil
import sqlite3
import sys
import threading
import time
from pathlib import Path

import httpx
import uvicorn

from . import observation, snapshots
from .storage import Store

HOME = (
    Path(
        os.environ["LOCALAPPDATA"]
        if os.name == "nt"
        else Path.home() / ".local" / "share"
    )
    / "ResaleEmpire"
)
CONFIG = HOME / "config.json"
DB = HOME / "observacion.sqlite3"
STOP = HOME / "parar"
LOG = logging.getLogger("personal")
URL = "http://127.0.0.1:3000"
ROOT = Path(__file__).resolve().parents[1]


@contextlib.contextmanager
def exclusive():
    with (HOME / "instance").open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise SystemExit("Otra instancia usa este directorio") from exc
        yield


def initialize():
    if CONFIG.exists():
        if not DB.exists():
            raise SystemExit("Falta la base. Restaura una copia antes de continuar.")
        return
    if DB.exists():
        raise SystemExit("Ya hay un libro. Recupera la configuración.")
    cfg = json.loads((ROOT / "scripts/config.example.json").read_text())
    cfg["environment"] = {
        k: secrets.token_urlsafe(36) for k in ("RESALE_TOKEN", "RESALE_FEED_TOKEN")
    }
    store = Store(DB, initial_minimum=1000)
    observation.protect(store)
    cfg["book"] = store.book
    with CONFIG.open("x", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def load():
    cfg = json.loads(CONFIG.read_text(encoding="utf-8-sig"))
    if not re.fullmatch(r"[a-f0-9]{32}", cfg["book"]):
        raise ValueError("Identidad de libro inválida")
    host = cfg["private_host"]
    if host and not re.fullmatch(r"[a-z0-9-]+[.][a-z0-9-]+[.]ts[.]net", host):
        raise ValueError("Nombre privado no válido")
    for key in list(os.environ):
        if key.startswith("RESALE_"):
            del os.environ[key]
    for key, value in cfg["environment"].items():
        if not re.fullmatch(
            r"RESALE_[A-Z0-9_]+|GOOGLE_APPLICATION_CREDENTIALS", key
        ) or key in {"RESALE_FIXTURES", "RESALE_OPENAI_KEY"}:
            raise ValueError("Opción desconocida")
        os.environ[key] = value
    if os.getenv("RESALE_EBAY_MODE", "off") not in {"off", "production"}:
        raise ValueError("Usa un libro exclusivo de producción")
    os.environ.update(RESALE_DB=str(DB), RESALE_PRIVATE_HOST=host, RESALE_OBSERVE="1")
    return cfg


def check(cfg):
    if (
        not DB.is_file()
        or DB.stat().st_size == 0
        or shutil.disk_usage(HOME).free < 128 * 1024**2
    ):
        raise OSError("Disco ausente o lleno")
    with contextlib.closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise OSError("Revisa la base")
    if Store(DB).book != cfg["book"]:
        raise ValueError("Libro distinto")


def healthy():
    try:
        return httpx.get(URL + "/health", trust_env=False, timeout=4).json() == {
            "ok": True
        }
    except (httpx.HTTPError, ValueError):
        return False


def maintenance(cfg):
    if not DB.is_file() or not DB.stat().st_size:
        return
    try:
        snapshots.backup(DB, cfg, automatic=True)
    except Exception as exc:
        LOG.error("copia fallida %s", type(exc).__name__)
        snapshots.write_json(
            HOME / "backup-status.json", {"ok": False, "time": time.time()}
        )
    if not DB.is_file():
        return
    store = Store(DB)
    if store.observing:
        report = observation.report(store)
        if report["dias"]:
            snapshots.write_json(HOME / "informe.json", report)


def run(cfg):
    STOP.unlink(missing_ok=True)
    for attempt in range(4):
        check(cfg)
        srv = uvicorn.Server(
            uvicorn.Config(
                "empire.web:create_app",
                factory=True,
                host="127.0.0.1",
                port=3000,
                access_log=False,
                proxy_headers=False,
                log_config=None,
                timeout_graceful_shutdown=12,
            )
        )
        done = threading.Event()
        failed = threading.Event()

        def watch(server=srv, end=done, dead=failed):
            count = miss = 0
            job = None
            while not end.wait(1):
                if STOP.exists():
                    server.should_exit = True
                    return
                count += 1
                if count % 3600 == 10 and (job is None or not job.is_alive()):
                    job = threading.Thread(target=maintenance, args=(cfg,), daemon=True)
                    job.start()
                if count % 30 == 0:
                    miss = 0 if healthy() else miss + 1
                    if miss >= 3:
                        dead.set()
                        server.should_exit = True
                        if not end.wait(30):
                            os._exit(1)
                        return

        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        try:
            LOG.info("inicio %d", attempt + 1)
            srv.run()
            if srv.started and not failed.is_set():
                return
        except (Exception, SystemExit) as exc:
            LOG.error("incidencia %s", type(exc).__name__)
        finally:
            done.set()
            watcher.join(6)
        LOG.error("fallo de servicio")
        if attempt < 3:
            for _ in range(5 * 2**attempt):
                if STOP.exists():
                    return
                time.sleep(1)
    raise SystemExit("Límite de reinicios alcanzado")


async def check_telegram():
    from .adapters import Telegram

    async with httpx.AsyncHTTPTransport(trust_env=False) as transport:
        await Telegram(
            os.environ["RESALE_BOT_TOKEN"], os.environ["RESALE_CHAT_ID"], transport
        ).check_recipient()
    print("Destinatario confirmado sin enviar mensajes")


def main():
    os.umask(0o077)
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name != "nt" and HOME.stat().st_mode & 0o077:
        raise SystemExit("Restringe los permisos del directorio a 700")
    handler = logging.handlers.RotatingFileHandler(
        HOME / "estado.log", maxBytes=512000, backupCount=3
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    LOG.addHandler(handler)
    LOG.setLevel(logging.INFO)
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "stop":
        STOP.touch()
        return
    if cmd == "status":
        print(HOME, "· espacio libre MiB", shutil.disk_usage(HOME).free // 2**20)
        if not healthy():
            raise SystemExit("Sin respuesta local. Revisa estado.log")
        print("Servidor accesible")
        return
    with exclusive():
        gate = HOME / "migrando"
        if cmd == "rollback-offline":
            if not gate.exists():
                raise SystemExit("Sin traslado pendiente")
            check(load())
            gate.unlink()
            return
        if gate.exists() and cmd != "offline":
            raise SystemExit("Origen inmovilizado por traslado")
        if cmd == "offline":
            return
        if cmd == "init":
            initialize()
            print("Configuración privada", CONFIG)
            return
        cfg = load()
        if cmd == "export":
            check(cfg)
            print(snapshots.export(DB, cfg, Path(sys.argv[2]).resolve()))
            return
        if cmd in {"restore", "import"}:
            src = Path(sys.argv[2]).resolve()
            meta = None
            if cmd == "import":
                meta = json.loads((src / "manifest.json").read_text(encoding="utf-8"))
                src = src / "resale.sqlite3"
            elif snapshots.ledger(src)["book"] != cfg["book"]:
                raise ValueError("Libro incorrecto")
            before = snapshots.restore(src, DB, meta)
            cfg["book"] = before["book"]
            if cmd == "import":
                cfg["environment"] = {
                    k: cfg["environment"][k]
                    for k in ("RESALE_TOKEN", "RESALE_FEED_TOKEN")
                }
                cfg["private_host"] = ""
            snapshots.write_json(CONFIG, cfg)
            print(
                "Libro verificado",
                before["book"],
                "· diario SHA-256",
                before["journal"],
            )
            return
        if cmd == "telegram-check":
            return asyncio.run(check_telegram())
        if cmd == "sources":
            from .sources import preflight

            check(cfg)
            print(
                preflight(os.environ, Store(DB))
                or "Sin fuentes autorizadas configuradas"
            )
            return
        if cmd in {"backup", "observe", "note", "report"}:
            check(cfg)
            store = Store(DB)
            observation.protect(store)
            if cmd == "backup":
                print(snapshots.backup(DB, cfg))
            if cmd == "observe":
                from .sources import preflight

                if not preflight(os.environ, store):
                    raise SystemExit("Configura una fuente primero")
                observation.begin(store)
                print("Inicio registrado. Arranca el servicio y activa el monitor.")
            if cmd == "note":
                observation.note(store, Path(sys.argv[2]))
            if cmd == "report":
                data = observation.report(store)
                snapshots.write_json(HOME / "informe.json", data)
                print(data["estado"], HOME / "informe.json")
            return
        if cmd == "run":
            return run(cfg)
        raise SystemExit("Usa init, run, stop, status u offline")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        LOG.error("error %s", type(exc).__name__)
        raise SystemExit(
            f"{type(exc).__name__}. Revisa la configuración, el libro y el espacio disponible."
        ) from None

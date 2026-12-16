"""Private, temporary FastAPI origin for the Android JVM contract test."""

import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

import uvicorn

from empire.web import create_app
from tests.test_engine import DEMO


def device(config):
    """Only for a single disposable emulator with both debug APKs installed."""
    adb = ["adb", "-e"]
    if (
        subprocess.check_output(adb + ["shell", "getprop", "ro.kernel.qemu"]).strip()
        != b"1"
    ):
        raise RuntimeError("Se requiere un emulador Android de prueba")
    package = "es.resale.empire.debug"
    run_as = "run-as " + package

    def instrument(stage):
        command = adb + ["shell", "am", "instrument", "-w", "-e", "labStage", stage]
        if stage == "restore":
            command.extend(["-e", "class", "es.resale.empire.PrivateOriginTest"])
        output = subprocess.check_output(
            command + [package + ".test/androidx.test.runner.AndroidJUnitRunner"],
            text=True,
            timeout=420,
        )
        print(output, flush=True)
        if "OK (" not in output or "FAILURES" in output:
            raise RuntimeError("Fallo en instrumentación " + stage)

    port = "tcp:" + str(json.loads(config.read_text())["port"])
    subprocess.run(adb + ["reverse", "--no-rebind", port, port], check=True)
    try:
        # Never pass the temporary token on the command line or in instrumentation extras.
        subprocess.run(
            adb
            + [
                "shell",
                "-T",
                run_as
                + " sh -c 'umask 077; mkdir -p no_backup && cat >no_backup/ephemeral.lab'",
            ],
            input=config.read_bytes(),
            check=True,
        )
        instrument("seed")
    finally:
        subprocess.run(adb + ["reverse", "--remove", port], check=True)
        subprocess.run(
            adb + ["shell", run_as + " rm -f no_backup/ephemeral.lab"], check=True
        )
    subprocess.run(adb + ["shell", "am", "force-stop", package], check=True)
    instrument("restore")


def main():
    clean = {k: v for k, v in os.environ.items() if not k.startswith("RESALE_")}
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        owner, reader = secrets.token_urlsafe(34), secrets.token_urlsafe(34)
        with patch.dict(
            os.environ,
            clean,
            clear=True,
            RESALE_DB=str(Path(tmp) / "lab.db"),
            RESALE_TOKEN=owner,
            RESALE_FEED_TOKEN=reader,
            RESALE_FIXTURES=str(DEMO),
        ):
            app = create_app()
        server = uvicorn.Server(
            uvicorn.Config(
                app, access_log=False, proxy_headers=False, log_level="warning"
            )
        )
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            else:
                raise RuntimeError("No arranca el laboratorio")
            config = Path(tmp) / "lab.json"
            config.write_text(
                json.dumps(
                    {"owner": owner, "reader": reader, "port": sock.getsockname()[1]}
                )
            )
            if sys.argv[1:] == ["--device"]:
                return device(config)
            subprocess.run(
                [
                    sys.argv[1] if len(sys.argv) > 1 else "./gradlew",
                    ":app:testDebugUnitTest",
                    "--tests",
                    "es.resale.empire.*",
                ],
                cwd="android",
                env={**clean, "RESALE_TEST_LAB": str(config)},
                check=True,
            )
        finally:
            server.should_exit = True
            thread.join(timeout=10)


if __name__ == "__main__":
    main()

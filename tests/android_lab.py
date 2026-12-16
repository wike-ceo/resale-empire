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

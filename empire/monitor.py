import asyncio
import contextlib
import logging
from datetime import UTC, datetime

from .adapters import Notifier
from .domain import Settings, Source
from .storage import Store

log = logging.getLogger(__name__)


class Monitor:
    def __init__(self, store: Store, source: Source, notifier: Notifier | None = None):
        self.store = store
        self.source = source
        self.notifier = notifier
        self.task = None
        self.lock = asyncio.Lock()
        self.lifecycle = asyncio.Lock()
        self.wake = asyncio.Event()
        self.last_success = self.count = self.error = None
        self.failures = self.revision = 0

    def status(self):
        return {
            "running": self.task is not None and not self.task.done(),
            "busy": self.lock.locked(),
            "last_success": self.last_success,
            "count": self.count,
            "error": self.error,
            "failures": self.failures,
            "revision": self.revision,
        }

    async def configure(self, settings: Settings):
        await asyncio.to_thread(self.store.configure, settings)
        self.wake.set()
        self.revision += 1

    async def start(self):
        async with self.lifecycle:
            if not self.status()["running"]:
                self.task = asyncio.create_task(self._run())
                self.revision += 1

    async def stop(self):
        async with self.lifecycle:
            if self.task:
                self.task.cancel()
                await asyncio.gather(self.task, return_exceptions=True)
                self.task = None
                self.revision += 1

    async def _fetch(self):
        for attempt in range(3):
            try:
                async with asyncio.timeout(10):
                    return await self.source.fetch()
            except (ConnectionError, TimeoutError):
                if attempt == 2:
                    raise
                await asyncio.sleep(0.25 * 2**attempt)

    async def scan(self):
        if self.lock.locked():
            return False
        async with self.lock:
            self.revision += 1
            try:
                snapshot = await self._fetch()
                # A cancelled thread can still commit. Keep the lock until SQLite finishes.
                write = asyncio.create_task(
                    asyncio.to_thread(self.store.ingest, snapshot)
                )
                try:
                    alerts = await asyncio.shield(write)
                except asyncio.CancelledError:
                    await asyncio.gather(write, return_exceptions=True)
                    raise
                self.count = len(snapshot)
                self.last_success = datetime.now(UTC).isoformat()
                self.error = None
                if self.notifier:
                    for title, message in alerts:
                        try:
                            async with asyncio.timeout(6):
                                await self.notifier.send(title, message)
                        except Exception:
                            self._fail("notificación")
            except (TimeoutError, ConnectionError):
                self._fail("red")
            except (ValueError, FileNotFoundError):
                self._fail("datos de origen")
            except Exception:
                self._fail("lectura o persistencia")
            finally:
                self.revision += 1
        return True

    def _fail(self, reason):
        self.error = reason
        self.failures += 1
        log.warning("Fallo de monitor: %s", reason)

    async def _run(self):
        while True:
            self.wake.clear()
            await self.scan()
            try:
                delay = await asyncio.to_thread(self.store.interval)
            except Exception:
                self._fail("configuración")
                delay = 60
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self.wake.wait(), delay)

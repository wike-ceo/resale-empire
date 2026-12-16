import asyncio
import contextlib
import logging
from datetime import UTC, datetime

from .adapters import Notifier
from .domain import Settings, Source
from .fleet import Fleet
from .storage import Store

log = logging.getLogger(__name__)


class Monitor:
    def __init__(
        self,
        store: Store,
        source: Source,
        notifier: Notifier | None = None,
        intelligence=None,
    ):
        self.intelligence = intelligence
        self.store = store
        self.source = source
        self.notifier = notifier
        self.store.queue_enabled = notifier is not None
        self.delivery_lock = asyncio.Lock()
        self.task = None
        self.lock = asyncio.Lock()
        self.lifecycle = asyncio.Lock()
        self.wake = asyncio.Event()
        self.last_success = self.count = self.error = None
        self.failures = self.revision = 0

    def status(self):
        return {
            "ai_available": bool(self.intelligence and self.intelligence.provider),
            "ebay_mode": ("sandbox" if self.source.browse.sandbox else "production")
            if isinstance(self.source, Fleet) and self.source.browse
            else "off",
            "notifications": self.notifier is not None,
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
                await asyncio.to_thread(self.store.desired, True)
                self.task = asyncio.create_task(self._run())
                self.revision += 1

    async def stop(self, *, shutdown=False):
        async with self.lifecycle:
            if not shutdown:
                await asyncio.to_thread(self.store.desired, False)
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
                partial_error = None
                if isinstance(self.source, Fleet):
                    snapshot = await self.source.fetch()
                    if self.source.skipped:
                        return True
                    partial_error = ", ".join(self.source.errors)
                    if partial_error and not snapshot.complete and not snapshot.query:
                        self._fail(partial_error)
                        return True
                else:
                    snapshot = await self._fetch()
                if self.intelligence and self.intelligence.provider:
                    await self.intelligence.enrich(
                        snapshot, await asyncio.to_thread(self.store.current), live=True
                    )
                self.store.queue_enabled = self.notifier is not None
                # A cancelled thread can still commit. Keep the lock until SQLite finishes.
                write = asyncio.create_task(
                    asyncio.to_thread(self.store.ingest, snapshot)
                )
                try:
                    await asyncio.shield(write)
                except asyncio.CancelledError:
                    await asyncio.gather(write, return_exceptions=True)
                    raise
                self.count = len(snapshot)
                self.last_success = datetime.now(UTC).isoformat()
                self.error = None
                if partial_error:
                    self._fail(partial_error)
                if self.notifier:
                    await self.flush()
            except (TimeoutError, ConnectionError):
                self._fail("red")
            except (ValueError, FileNotFoundError):
                self._fail("datos de origen")
            except Exception:
                self._fail("lectura o persistencia")
            finally:
                self.revision += 1
        return True

    async def flush(self):
        if not self.notifier or self.delivery_lock.locked():
            return
        async with self.delivery_lock:
            for _ in range(10):
                due = await asyncio.to_thread(self.store.pending)
                if not due:
                    break
                seq, attempts, message, status = due[0]
                if message is not None:
                    attempts += 1
                    try:
                        async with asyncio.timeout(6):
                            await self.notifier.send(*message)
                        status = "sent"
                    except Exception:
                        self._fail("notificación")
                        status = "failed" if attempts >= 5 else "pending"
                await asyncio.to_thread(self.store.delivered, seq, attempts, status)
                self.revision += 1

    async def delivery_worker(self):
        while True:
            await asyncio.sleep(5)
            if not self.lock.locked():
                try:
                    await self.flush()
                except Exception:
                    self._fail("cola")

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
                if isinstance(self.source, Fleet) and self.source.browse:
                    delay = min(
                        delay,
                        (await asyncio.to_thread(self.store.current)).browse_interval,
                    )
            except Exception:
                self._fail("configuración")
                delay = 60
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self.wake.wait(), delay)

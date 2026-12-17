import asyncio
import contextlib
import logging
import time
from datetime import UTC, datetime

from .adapters import DeliveryError, Notifier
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
        self.started = time.monotonic()
        self.next_scan = None
        self.intelligence = intelligence
        self.store = store
        self.source = source
        self.notifier = notifier
        self.store.queue_enabled = notifier is not None
        self.delivery_lock = asyncio.Lock()
        self.delivery_wake = asyncio.Event()
        self.worker = None
        self.task = None
        self.lock = asyncio.Lock()
        self.lifecycle = asyncio.Lock()
        self.wake = asyncio.Event()
        self.last_success = self.count = self.error = None
        self.failures = self.revision = 0

    def status(self):
        return {
            "uptime": round(time.monotonic() - self.started),
            "next_scan": self.next_scan if self.task and not self.task.done() else None,
            "ai_available": bool(self.intelligence and self.intelligence.provider),
            "ebay_mode": ("sandbox" if self.source.browse.sandbox else "production")
            if isinstance(self.source, Fleet) and self.source.browse and not self.source.wallapop
            else "off",
            "wallapop_live": isinstance(self.source, Fleet) and self.source.wallapop,
            "notifications": self.notifier is not None,
            "worker": self.worker is not None and not self.worker.done(),
            "running": self.task is not None and not self.task.done(),
            "busy": self.lock.locked(),
            "last_success": self.last_success,
            "count": self.count,
            "error": self.error,
            "failures": self.failures,
            "revision": self.revision,
        }

    async def configure(self, settings: Settings, expected=None):
        await asyncio.to_thread(self.store.configure, settings, expected)
        self.wake.set()
        self.delivery_wake.set()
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

            if isinstance(self.source, Fleet) and self.source.wallapop:
                await self.source.browse.aclose()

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
            started = time.monotonic()
            failures = self.failures
            previous = self.last_success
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
                    if self.worker and not self.worker.done():
                        self.delivery_wake.set()
                    else:
                        await self.flush()
            except (TimeoutError, ConnectionError):
                self._fail("red")
            except (ValueError, FileNotFoundError):
                self._fail("datos de origen")
            except Exception:
                self._fail("lectura o persistencia")
            finally:
                self.revision += 1
                try:
                    if previous != self.last_success or failures != self.failures:
                        await asyncio.to_thread(
                            self.store.cycle,
                            self.last_success
                            if previous != self.last_success
                            else None,
                            round((time.monotonic() - started) * 1000),
                            failures != self.failures,
                        )
                except Exception:
                    self._fail("estadísticas")
        return True

    async def flush(self):
        if not self.notifier or self.delivery_lock.locked():
            return
        async with self.delivery_lock:
            for _ in range(10):
                due = await asyncio.to_thread(self.store.pending, True)
                if not due:
                    break
                seq, attempts, message, status, lease = due[0]
                receipt = None
                delay = 0
                if message is not None:
                    attempts += 1
                    try:
                        async with asyncio.timeout(6):
                            receipt = await self.notifier.send(*message)
                        status = "sent"
                    except Exception as error:
                        self._fail("notificación")
                        permanent = False
                        if isinstance(error, DeliveryError):
                            permanent = error.permanent
                            delay = error.retry_after
                        status = "failed" if permanent or attempts >= 5 else "pending"
                await asyncio.to_thread(
                    self.store.delivered,
                    seq,
                    attempts,
                    status,
                    lease,
                    receipt=receipt,
                    retry_after=delay,
                )
                self.revision += 1
                if status == "sent":
                    return True
        return False

    async def delivery_worker(self):
        """Independent watchdog and dispatch loop. Wake immediately on committed scans."""
        heartbeat = 0
        while True:
            self.delivery_wake.clear()
            delay = 5 if self.notifier else 30
            try:
                if time.monotonic() >= heartbeat:
                    await asyncio.to_thread(self.store.heartbeat)
                    self.revision += 1
                    heartbeat = time.monotonic() + 30
                    if (
                        self.task
                        and self.task.done()
                        and await asyncio.to_thread(self.store.desired)
                    ):
                        async with self.lifecycle:
                            if (
                                self.task
                                and self.task.done()
                                and await asyncio.to_thread(self.store.desired)
                            ):
                                self.task = asyncio.create_task(self._run())
                if self.notifier and await self.flush():
                    delay = 1.05
            except Exception:
                self._fail("cola")
                self.revision += 1
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self.delivery_wake.wait(), delay)

    def _fail(self, reason):
        self.error = reason
        self.failures += 1
        log.warning("Fallo de monitor: %s", reason)

    async def _run(self):
        while True:
            self.next_scan = None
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
                self.next_scan = time.time() + delay
                await asyncio.wait_for(self.wake.wait(), delay)

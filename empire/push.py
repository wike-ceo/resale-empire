"""Optional, single-owner wakeups. The durable source is still the SQLite feed."""

import asyncio
import os
import time
from dataclasses import dataclass, field

from pydantic import Field

from .domain import Model


class Registration(Model):
    installation: str = Field(pattern=r"^[a-f0-9]{32}$")
    session: str = Field(pattern=r"^[a-f0-9]{32}$")
    token: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9:_-]{32,4096}$", repr=False
    )


@dataclass
class Lease:
    session: str
    token: str = field(repr=False)
    expires: float
    delivered: tuple
    retry_at: float = 0
    failures: int = 0


def firebase_sender():
    if os.getenv("RESALE_FCM_ENABLED") != "1":
        return None
    import firebase_admin
    from firebase_admin import messaging

    app = firebase_admin.initialize_app(
        options={"httpTimeout": 12}, name="resale-personal"
    )

    def send(token):
        try:
            messaging.send(
                messaging.Message(
                    token=token,
                    data={"sync": "1"},
                    android=messaging.AndroidConfig(
                        priority="normal", collapse_key="resale-sync", ttl=3600
                    ),
                ),
                app=app,
            )
        except messaging.UnregisteredError:
            return False
        return True

    return send


class Wakeups:
    """Volatile, bounded leases, attached to one authenticated server and book."""

    def __init__(self, send, clock=time.monotonic):
        self.send = send
        self.clock = clock
        self.devices = {}

    def register(self, cmd, revision):
        key = cmd.installation
        old = self.devices.get(key)
        if cmd.token is None:
            if old and old.session == cmd.session:
                del self.devices[key]
            return False
        if not self.send:
            return False
        for other, lease in list(self.devices.items()):
            if lease.token == cmd.token or self.clock() >= lease.expires:
                del self.devices[other]
        if len(self.devices) >= 8 and key not in self.devices:
            return False
        if old and old.session == cmd.session and old.token == cmd.token:
            old.expires = self.clock() + 86400
            self.devices[key] = old
        else:
            self.devices[key] = Lease(
                cmd.session, cmd.token, self.clock() + 86400, revision
            )
        return True

    async def tick(self, revision):
        for key, lease in list(self.devices.items()):
            if self.devices.get(key) is not lease:
                continue
            if self.clock() >= lease.expires:
                del self.devices[key]
                continue
            if lease.delivered == revision or lease.retry_at > self.clock():
                continue
            try:
                accepted = await asyncio.to_thread(self.send, lease.token)
            except Exception:
                lease.failures += 1
                if lease.failures >= 5:
                    lease.delivered = revision
                    lease.failures = 0
                lease.retry_at = self.clock() + min(900, 30 * 2**lease.failures)
                continue
            if not accepted and self.devices.get(key) is lease:
                del self.devices[key]
            lease.delivered = revision
            lease.failures = 0

    async def run(self, monitor):
        while True:
            await asyncio.sleep(15)
            if self.devices:
                try:
                    revision = await asyncio.to_thread(monitor.store.notice_revision)
                    await self.tick((revision, monitor.failures))
                except Exception:
                    # No credentials or third-party exception payloads in logs.
                    await asyncio.sleep(45)

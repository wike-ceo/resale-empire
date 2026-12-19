"""Private, in-memory push tests. No connection to Google."""

import os
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import httpx

from empire.push import Registration, Wakeups
from empire.web import create_app
from tests.test_engine import DEMO


class Push(unittest.IsolatedAsyncioTestCase):
    async def test_device_contract(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))
        owner, reader = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        self.enterContext(
            patch.dict(
                os.environ,
                RESALE_TOKEN=owner,
                RESALE_FEED_TOKEN=reader,
                RESALE_DB=str(Path(tmp) / "db"),
                RESALE_FIXTURES=str(DEMO),
                RESALE_TELEGRAM_ENABLED="0",
                RESALE_EBAY_MODE="off",
                RESALE_OPENAI_KEY="",
            )
        )
        self.enterContext(
            patch("empire.push.firebase_sender", return_value=Mock(return_value=True))
        )
        app = create_app()
        await self.enterAsyncContext(app.router.lifespan_context(app))
        client = await self.enterAsyncContext(
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://localhost"
            )
        )
        command = {
            "installation": "d" * 32,
            "session": "a" * 32,
            "token": secrets.token_urlsafe(64),
        }
        headers = {"Authorization": "Bearer " + owner}
        endpoint = "/api/device"
        self.assertEqual(
            (await client.put(endpoint, json=command, headers=headers)).status_code, 412
        )
        headers["X-Resale-Book"] = app.state.monitor.store.book
        limited = headers | {"Authorization": "Bearer " + reader}
        self.assertEqual(
            (await client.put(endpoint, json=command, headers=limited)).status_code, 401
        )
        invalid = await client.put(
            endpoint, json=command | {"token": "x"}, headers=headers
        )
        self.assertEqual(invalid.status_code, 422)
        for _ in range(2):
            r = await client.put(endpoint, json=command, headers=headers)
            self.assertEqual(r.json(), {"enabled": True, "registered": True})
        command.pop("token")
        r = await client.put(endpoint, json=command, headers=headers)
        self.assertFalse(r.json()["registered"])

    async def test_rotation_dedup_revocation_and_expiry(self):
        now = [0]
        send = Mock(return_value=True)
        push = Wakeups(send, lambda: now[0])

        def command(token, session="a"):
            return Registration(
                installation="b" * 32, session=session * 32, token=token
            )

        first = command(secrets.token_urlsafe(32))
        self.assertNotIn(first.token, repr(first))
        self.assertFalse(Wakeups(None).register(first, (0, 0)))
        self.assertTrue(push.register(first, (0, 0)))
        await push.tick((0, 0))
        send.assert_not_called()
        await push.tick((1, 0))
        await push.tick((1, 0))
        send.assert_called_once_with(first.token)
        second = command(secrets.token_urlsafe(32), "c")
        push.register(second, (1, 0))
        push.register(command(None), (1, 0))
        await push.tick((2, 0))
        send.assert_called_with(second.token)
        push.register(command(None, "c"), (2, 0))
        await push.tick((3, 0))
        self.assertEqual(send.call_count, 2)
        push.register(second, (3, 0))
        now[0] = 86401
        await push.tick((4, 0))
        self.assertFalse(push.devices)
        self.assertEqual(send.call_count, 2)

    async def test_retry_and_invalid_token(self):
        now = [0]
        send = Mock(side_effect=[OSError(), False])
        push = Wakeups(send, lambda: now[0])
        push.register(
            Registration(
                installation="a" * 32, session="b" * 32, token=secrets.token_urlsafe(32)
            ),
            (0, 0),
        )
        await push.tick((1, 0))
        await push.tick((1, 0))
        self.assertEqual(send.call_count, 1)
        now[0] = 61
        await push.tick((1, 0))
        self.assertFalse(push.devices)

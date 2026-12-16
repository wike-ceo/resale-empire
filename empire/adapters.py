import asyncio
import json
import re
from pathlib import Path
from typing import Annotated, Protocol

import httpx
from pydantic import Field, TypeAdapter

from .domain import Listing

SNAPSHOT = TypeAdapter(Annotated[list[Listing], Field(max_length=1000)])


class Fixtures:
    def __init__(self, path: Path):
        self.path = path

    def _read(self):
        with self.path.open("rb") as file:
            body = file.read(4_000_001)
        if len(body) > 4_000_000:
            raise ValueError("Instantánea demasiado grande")
        rows = SNAPSHOT.validate_json(body)
        if any(
            item.origin != "sintético" or item.platform != "demo" or item.feed != "file"
            for item in rows
        ):
            raise ValueError("La demo solo admite datos sintéticos")
        return rows

    async def fetch(self) -> list[Listing]:
        return await asyncio.to_thread(self._read)


class Notifier(Protocol):
    async def send(self, title: str, message: str) -> int | None: ...


class DeliveryError(RuntimeError):
    def __init__(self, *, permanent=False, retry_after=0):
        self.permanent = permanent
        self.retry_after = retry_after
        super().__init__("Entrega no confirmada")


class Telegram:
    """Transport injected explicitly. The local demo never enables this adapter."""

    def __init__(self, token: str, chat_id: str, transport: httpx.AsyncBaseTransport):
        if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token) or not re.fullmatch(
            r"-?[0-9]+", chat_id
        ):
            raise ValueError("Configuración de Telegram inválida")
        self._url = f"https://api.telegram.org/bot{token}/sendMessage"
        self._chat_id = chat_id
        self._transport = transport

    async def check_recipient(self):
        """Read-only Bot API check. No messages or updates."""
        request = httpx.Request(
            "POST",
            self._url.rsplit("/", 1)[0] + "/getChat",
            json={"chat_id": self._chat_id},
        )
        async with asyncio.timeout(6):
            response = await self._transport.handle_async_request(request)
            try:
                raw = bytearray()
                async for part in response.aiter_bytes():
                    if len(raw) + len(part) > 65536:
                        raise DeliveryError()
                    raw.extend(part)
                data = json.loads(raw)
                if (
                    not response.is_success
                    or data.get("ok") is not True
                    or str(data["result"]["id"]) != self._chat_id
                ):
                    raise DeliveryError()
            finally:
                await response.aclose()

    async def send(self, title: str, message: str):
        # Use the transport directly: HTTP client request logs would include the bot token.
        request = httpx.Request(
            "POST",
            self._url,
            json={
                "chat_id": self._chat_id,
                "text": f"{title}\n{message}",
                "link_preview_options": {"is_disabled": True},
            },
        )
        try:
            async with asyncio.timeout(5):
                response = await self._transport.handle_async_request(request)
                try:
                    content = bytearray()
                    async for chunk in response.aiter_bytes():
                        if len(content) + len(chunk) > 65536:
                            raise DeliveryError()
                        content.extend(chunk)
                    try:
                        data = json.loads(content)
                    except (ValueError, RecursionError):
                        data = {}
                    if not isinstance(data, dict):
                        data = {}
                    code = (
                        data.get("error_code")
                        if response.is_success
                        else response.status_code
                    )
                    if code == 429:
                        params = data.get("parameters")
                        wait = (
                            params.get("retry_after")
                            if isinstance(params, dict)
                            else None
                        )
                        if type(wait) is not int or wait <= 0:
                            header = response.headers.get("Retry-After", "")
                            wait = (
                                int(header)
                                if header.isdecimal() and len(header) <= 10
                                else 60
                            )
                        raise DeliveryError(retry_after=max(1, min(253402300799, wait)))
                    if response.is_success and data.get("ok") is True:
                        result = data.get("result")
                        receipt = (
                            result.get("message_id")
                            if isinstance(result, dict)
                            else None
                        )
                        return (
                            receipt
                            if type(receipt) is int and 0 < receipt < 2**63
                            else None
                        )
                    if (
                        type(code) is int
                        and 400 <= code < 500
                        and code not in (408, 409, 425)
                    ):
                        raise DeliveryError(permanent=True)
                finally:
                    await response.aclose()
        except (httpx.HTTPError, ValueError, TimeoutError, AttributeError):
            pass
        raise DeliveryError()

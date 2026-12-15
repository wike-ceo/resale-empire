import asyncio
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
    async def send(self, title: str, message: str) -> None: ...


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
                    await response.aread()
                    if response.is_success and response.json().get("ok") is True:
                        return
                finally:
                    await response.aclose()
        except (httpx.HTTPError, ValueError, TimeoutError, AttributeError):
            pass
        raise RuntimeError("No se pudo enviar la alerta")

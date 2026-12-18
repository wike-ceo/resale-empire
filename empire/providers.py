"""Optional, text-only extraction through fixed OpenAI-compatible endpoints."""

import asyncio
import hashlib
import os
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .intelligence import Intelligence, InvalidExtraction, OpenAI

ENDPOINTS = {
    "nvidia": "https://integrate.api.nvidia.com/v1/chat/completions",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "openrouter": "https://openrouter.ai/api/v1/chat/completions",
    "openai": "https://api.openai.com/v1/chat/completions",
}


class Route(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    provider: Literal["nvidia", "gemini", "groq", "openrouter", "openai"]
    model: str = Field(pattern=r"^[a-zA-Z0-9._:/-]{1,120}$")
    consent: Literal["sin_cargos_verificado", "pago_autorizado"]
    daily: int = Field(ge=1, le=500)
    interval: int = Field(default=60, ge=5, le=86400)
    timeout: int = Field(default=6, ge=1, le=8)
    maximum_cents: int = Field(default=0, ge=0, le=10000)


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    routes: list[Route] = Field(min_length=1, max_length=5)
    daily_cents: int = Field(default=0, ge=0, le=10000)
    monthly_cents: int = Field(default=0, ge=0, le=100000)
    paid: bool = False


def configured(store):
    path = os.getenv("RESALE_PROVIDER_FILE")
    if not path:
        return None
    try:
        return Pool(
            store, Plan.model_validate_json(Path(path).read_bytes()), os.environ
        )
    except (OSError, ValueError, KeyError):
        return None


def sanitized(text):
    return re.sub(
        r"(?i)https?://\S+|\S+@\S+|@\w+|(?:\+?\d[ .()-]*){7,}|[A-Za-z0-9_-]{28,}",
        "[omitido]",
        text,
    )


class Pool:
    def __init__(self, store, plan, env, transport=None):
        self.store = store
        self.plan = plan
        self.name = (
            "routes/" + hashlib.sha256(plan.model_dump_json().encode()).hexdigest()
        )
        self.routes = []
        for route in plan.routes:
            if (route.consent == "pago_autorizado") != plan.paid or (
                route.maximum_cents > 0
            ) != plan.paid:
                raise ValueError("No mezcles rutas de pago y gratuitas")
            key = env.get("RESALE_AI_" + route.provider.upper())
            if key:
                client = OpenAI(key, transport)
                client.endpoint = ENDPOINTS[route.provider]
                client.model = route.model
                client.json_object = route.provider != "openai"
                self.routes.append((route, client))
        if not self.routes:
            raise ValueError("Faltan claves")
        with store.connection() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS provider_calls(seq INTEGER PRIMARY KEY,provider TEXT,stamp REAL,cents INTEGER,state TEXT,tokens INTEGER)"
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS by_provider_time ON provider_calls(provider,stamp)"
            )

    def book(self, route):
        now = time.time()
        month = (
            datetime.now(UTC)
            .replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            .timestamp()
        )
        with self.store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            cfg = self.store.settings(db)
            if cfg.ai != "providers" or cfg.ai_daily == 0:
                return None
            recent = db.execute(
                "SELECT stamp,state FROM provider_calls WHERE provider=? AND stamp>? ORDER BY seq DESC LIMIT 3",
                (route.provider, now - 86400),
            ).fetchall()
            pause = route.interval
            if len(recent) == 3 and all(r[1] != "ok" for r in recent):
                pause = max(pause, 3600)
            if recent and now - recent[0][0] < pause:
                return None
            calls, same, day, period = db.execute(
                """SELECT count(*) FILTER(WHERE stamp>?), count(*) FILTER(WHERE stamp>? AND provider=?),coalesce(sum(cents) FILTER(WHERE stamp>?),0),coalesce(sum(cents) FILTER(WHERE stamp>=?),0) FROM provider_calls WHERE stamp>=?""",
                (
                    now - 86400,
                    now - 86400,
                    route.provider,
                    now - 86400,
                    month,
                    min(month, now - 86400),
                ),
            ).fetchone()
            fee = route.maximum_cents
            if (
                calls >= cfg.ai_daily
                or same >= route.daily
                or day + fee > self.plan.daily_cents
                or period + fee > min(self.plan.monthly_cents, cfg.ai_budget)
            ):
                return None
            return db.execute(
                "INSERT INTO provider_calls(provider,stamp,cents,state,tokens) VALUES(?,?,?,'pendiente',0)",
                (route.provider, now, fee),
            ).lastrowid

    def close(self, seq, state, tokens):
        with self.store.connection() as db:
            db.execute(
                "UPDATE provider_calls SET state=?,tokens=? WHERE seq=?",
                (state, tokens, seq),
            )

    async def extract(self, text, photo):
        for route, client in self.routes:
            seq = await asyncio.to_thread(self.book, route)
            if seq is None:
                continue
            state = "error"
            tokens = 0
            try:
                async with asyncio.timeout(route.timeout):
                    result, tokens = await client.extract(sanitized(text), None)
                state = "ok"
                return result, tokens
            except InvalidExtraction as exc:
                tokens = exc.tokens
                state = "formato"
            except Exception as exc:
                state = type(exc).__name__
            finally:
                await asyncio.to_thread(self.close, seq, state, tokens)
        raise InvalidExtraction(0)


class Selective(Intelligence):
    def __init__(self, store, pool, legacy):
        self.legacy = legacy
        self.pool = pool
        super().__init__(store, pool or legacy)

    async def enrich(self, items, cfg, *, live=False):
        if cfg.ai != "providers":
            return await Intelligence(self.store, self.legacy).enrich(
                items, cfg, live=live
            )
        if not self.pool:
            return
        # Select before entering the external pipeline. Avoid per-row write transactions
        # on repeated, already classified listings.
        selected = await asyncio.to_thread(self.select, items, cfg)
        await super().enrich(selected, cfg, live=live)

    def select(self, items, cfg):
        from .catalog import analyze
        from .intelligence import fingerprint

        with self.store.connection() as db:
            db.execute("BEGIN")
            done = {
                row[0]
                for row in db.execute(
                    "SELECT digest FROM ai_cache WHERE provider=? UNION SELECT digest FROM ai_calls WHERE stamp>?",
                    (self.pool.name, time.time() - 3600),
                )
            }

            if not any(
                item.origin == "observado"
                and fingerprint(item, cfg.ai_photos) not in done
                for item in items
            ):
                return []
            values = analyze(
                db,
                {item.external_id: item for item in items},
                cfg.model_copy(update={"ai": "rules"}),
            )
        eligible = []
        seen = set()
        for item in items:
            identity = item.shared_ref or item.external_id
            if fingerprint(item, cfg.ai_photos) in done:
                continue
            value = values[item.external_id]
            if (
                item.origin != "observado"
                or value["duplicate"]
                or value["owned"]
                or identity in seen
                or not value["in_range"]
                or value["risk"]
                or (value["margin"] is not None and value["margin"] <= 0)
            ):
                continue
            seen.add(identity)
            eligible.append(item)
        return eligible

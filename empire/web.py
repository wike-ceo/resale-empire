"""Local application. No ambient credentials, cookies or external resources."""

import asyncio
import os
import shutil
import sqlite3
from collections import OrderedDict
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal

import httpx
from fastapi import FastAPI, Query, Request
from fastapi import Path as Param
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import AwareDatetime, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from security import authorized

from . import observation, panel, providers, push, statement
from .adapters import Telegram
from .alerts import Favorite
from .calibration import ModelChange
from .commercial import Decision
from .domain import Model, Settings
from .finance import Conflict, Movement
from .intelligence import OpenAI
from .inventory import InventoryMetaInput
from .learning import DecisionInput, OutcomeInput, Scope
from .monitor import Monitor
from .simulation import Replay, Scenario, compare
from .simulator import (
    SimEvent,
    SimulationConfig,
    compare_strategies,
    simulate_chronological,
)
from .sources import configured, database_path
from .storage import Store

Page = Annotated[int, Query(ge=1, le=1_000_000)]
Size = Annotated[int, Query(ge=1, le=100)]
ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
PANEL_JS = {"shell.js", "reports.js", "explore.js", "areas.js"}
PUBLIC = {
    *("/" + name for name in PANEL_JS),
    "/",
    "/app.js",
    "/tracking.js",
    "/analytics.js",
    "/commercial.js",
    "/performance.js",
    "/style.css",
    "/categories.json",
    "/health",
}
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src https://i.ebayimg.com https://cdn.wallapop.com; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-store",
}


def problem(code):
    return JSONResponse(
        {"error": "Solicitud rechazada"}, status_code=code, headers=HEADERS
    )


def create_app():
    token = os.environ.get("RESALE_TOKEN", "")
    if not authorized("Bearer " + token, token):
        raise RuntimeError(
            "Configura RESALE_TOKEN (32-128 caracteres base64url sin relleno)"
        )
    feed_token = os.environ.get("RESALE_FEED_TOKEN", "")
    if feed_token and (
        feed_token == token or not authorized("Bearer " + feed_token, feed_token)
    ):
        raise RuntimeError("Credencial de lectura inválida o reutilizada")
    private_host = os.getenv("RESALE_PRIVATE_HOST")
    observe = os.getenv("RESALE_OBSERVE") == "1"
    database = database_path(os.environ)
    store = Store(database, initial_minimum=1000)
    if observe:
        observation.protect(store)
    observe = store.observing
    source = configured(
        dict(os.environ, RESALE_OBSERVE="1") if observe else os.environ,
        ROOT.parent / "fixtures/demo.json",
        store,
    )
    api_key = os.environ.get("RESALE_OPENAI_KEY")
    ai = providers.Selective(
        store, providers.configured(store), OpenAI(api_key) if api_key else None
    )
    transport = notifier = None
    if os.environ.get("RESALE_TELEGRAM_ENABLED") == "1":
        transport = httpx.AsyncHTTPTransport(trust_env=False)
        notifier = Telegram(
            os.environ.get("RESALE_BOT_TOKEN", ""),
            os.environ.get("RESALE_CHAT_ID", ""),
            transport,
        )
    monitor = Monitor(store, source, notifier, ai)
    wakeups = push.Wakeups(push.firebase_sender())

    @asynccontextmanager
    async def lifespan(app):
        worker = None
        sender = asyncio.create_task(wakeups.run(monitor)) if wakeups.send else None
        try:
            if await asyncio.to_thread(monitor.store.desired):
                await monitor.start()
            monitor.worker = worker = asyncio.create_task(monitor.delivery_worker())
            yield
        finally:
            if sender:
                sender.cancel()
                await asyncio.gather(sender, return_exceptions=True)
            if worker:
                worker.cancel()
                await asyncio.gather(worker, return_exceptions=True)
            await monitor.stop(shutdown=True)
            if source.browse and not source.wallapop:
                await source.browse.client.aclose()
            if transport:
                await transport.aclose()

    app = FastAPI(
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        redirect_slashes=False,
    )
    app.state.monitor = monitor

    @app.middleware("http")
    async def protect(request: Request, call_next):
        headers = request.headers
        origin = headers.get("origin")
        if (
            len(headers.getlist("origin")) > 1
            or origin is not None
            and origin
            != (
                f"https://{private_host}"
                if private_host and headers.get("host") == private_host
                else str(request.base_url).rstrip("/")
            )
        ) or headers.get("sec-fetch-site") == "cross-site":
            return problem(403)
        private = request.url.path not in PUBLIC or request.method != "GET"
        if private and (
            len(headers.getlist("authorization")) != 1
            or not (
                authorized(headers.get("authorization"), token)
                or request.method == "GET"
                and request.url.path in ("/api/notifications", "/api/events")
                and authorized(headers.get("authorization"), feed_token)
            )
        ):
            return problem(401)
        if request.method in {"POST", "PUT", "DELETE", "PATCH"}:
            try:
                if (
                    not database.is_file()
                    or shutil.disk_usage(database.parent).free < 128 * 1024**2
                ):
                    return problem(507)
            except OSError:
                return problem(507)
        if observe and request.url.path in {
            "/api/movements",
            "/api/stock-stage",
            "/api/inventory/meta",
            "/api/outcomes",
        }:
            return problem(403)
        books = headers.getlist("x-resale-book")
        if private and books and books != [store.book]:
            return problem(412)
        if request.method in {"POST", "PUT", "DELETE", "PATCH"}:
            size = headers.get("content-length", "")
            if (
                len(headers.getlist("content-length")) != 1
                or not size.isdecimal()
                or len(size) > 6
                or int(size) > 65536
                or "transfer-encoding" in headers
            ):
                return problem(413)
            if (
                request.method == "PUT"
                or request.url.path
                in {
                    "/api/movements",
                    "/api/movements/check",
                    "/api/statement",
                    "/api/stock-page",
                    "/api/inbox",
                    "/api/outcomes",
                    "/api/inventory/meta",
                    "/api/models/evaluate",
                    "/api/decisions",
                    "/api/models",
                    "/api/simulate",
                    "/api/capital",
                }
            ) and (
                len(headers.getlist("content-type")) != 1
                or headers.get("content-type", "").split(";")[0] != "application/json"
            ):
                return problem(415)
        try:
            response = await call_next(request)
        except (sqlite3.OperationalError, OSError):
            return problem(503)
        except Exception:
            return problem(500)
        response.headers.update(HEADERS)
        return response

    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["127.0.0.1", "localhost"]
        + ([private_host] if private_host else []),
    )

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        # Pydantic also returns the original input and exception context.
        # Unknown field names may themselves contain private data.
        details = []
        for err in exc.errors():
            loc = err["loc"][:-1] if err["type"] == "extra_forbidden" else err["loc"]
            details.append({"loc": loc, "type": err["type"], "msg": err["msg"]})
        return JSONResponse(
            {"error": str(details)[:400]}, status_code=422, headers=HEADERS
        )

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/categories.json")
    def categories():
        return FileResponse(STATIC / "categories.json", media_type="application/json")

    @app.get("/app.js")
    def script():
        return FileResponse(STATIC / "app.js", media_type="text/javascript")

    @app.get("/analytics.js")
    def analytics_script():
        return FileResponse(STATIC / "analytics.js", media_type="text/javascript")

    @app.get("/commercial.js")
    def commercial_script():
        return FileResponse(STATIC / "commercial.js", media_type="text/javascript")

    @app.get("/tracking.js")
    def tracking_script():
        return FileResponse(STATIC / "tracking.js", media_type="text/javascript")

    @app.get("/performance.js")
    def performance_script():
        return FileResponse(STATIC / "performance.js", media_type="text/javascript")

    @app.get("/style.css")
    def style():
        return FileResponse(STATIC / "style.css")

    @app.get("/health")
    def health():
        monitor.store.interval()
        return {"ok": True}

    @app.get("/api/system")
    def diagnostics():
        mode = store.current().ai
        active = bool(
            ai.pool if mode == "providers" else ai.legacy if mode == "openai" else None
        )
        return observation.diagnostic(store) | {
            "degraded": mode != "rules" and not active,
            "routes": [r.provider for r, _ in ai.pool.routes] if ai.pool else [],
            "active": active,
            "firebase": bool(wakeups.send),
            "devices": len(wakeups.devices),
            "telegram": bool(notifier),
            "ai": bool(ai.provider),
        }

    @app.get("/api/observation")
    def trial():
        return observation.report(store) if observe else problem(409)

    # Bounded per application/book. Serialize misses so parallel tabs share one analysis.
    dashboard_lock = Lock()
    cached_revision = None
    cached_pages = OrderedDict()
    analysis = {}

    @app.get("/api/dashboard")
    def dashboard(
        page: Page = 1,
        size: Size = 12,
        mode: Literal["all", "in_range", "opportunity"] = "all",
        order: Literal[
            "new",
            "score",
            "risk",
            "confidence",
            "liquidity",
            "margin",
            "sales",
            "cost",
            "days",
            "probability",
            "daily",
            "drop",
            "roi",
        ] = "score",
        alert_page: Page = 1,
        catalog_page: Page = 1,
        stock_page: Page = 1,
        watch: Annotated[str, Query(max_length=20)] = "",
        filters: Annotated[str, Query(max_length=3000)] = "{}",
        rows_only: bool = False,
    ):
        try:
            criteria = panel.Filters.model_validate_json(filters)
        except ValueError:
            return problem(422)
        nonlocal cached_revision
        key = (
            page,
            size,
            mode,
            order,
            alert_page,
            catalog_page,
            stock_page,
            watch,
            criteria.model_dump_json(),
            rows_only,
        )
        with dashboard_lock:
            status = monitor.status()
            status["observation"] = observe
            if cached_revision != status["revision"]:
                cached_revision = status["revision"]
                cached_pages.clear()
                analysis.clear()
            if key not in cached_pages:
                cached_pages[key] = monitor.store.dashboard(
                    page,
                    size,
                    mode,
                    order,
                    alert_page,
                    catalog_page,
                    stock_page,
                    watch,
                    criteria,
                    rows_only,
                    analysis_cache=analysis,
                )
                if len(cached_pages) > 8:
                    cached_pages.popitem(last=False)
            cached_pages.move_to_end(key)
            return {**cached_pages[key], "health": status}

    @app.post("/api/stock-page")
    def stock_page(query: panel.StockPage):
        return store.stock_page(query)

    @app.post("/api/statement")
    def ledger(query: statement.Report):
        with store.connection() as db:
            return statement.report(db, query)

    @app.post("/api/inbox")
    def inbox(query: panel.Inbox):
        with store.connection() as db:
            return panel.inbox(db, query, store.settings(db).critical_score)

    @app.put("/api/read")
    def mark(cmd: panel.Receipt):
        try:
            with store.connection() as db:
                panel.mark_read(db, cmd)
        except Conflict:
            return problem(409)
        monitor.revision += 1
        return {"ok": True}

    @app.put("/api/stock-stage")
    def stage(cmd: panel.Step):
        try:
            with store.connection() as db:
                panel.change(db, cmd)
        except Conflict:
            return problem(409)
        monitor.revision += 1
        return {"ok": True}

    @app.put("/api/favorites")
    async def favorite(command: Favorite):
        try:
            result = await asyncio.to_thread(store.favorite, command)
        except ValueError:
            return problem(409)
        monitor.revision += 1
        return result

    @app.put("/api/device")
    async def device(request: Request, cmd: push.Registration):
        if request.headers.get("x-resale-book") != store.book:
            return problem(412)
        if not wakeups.send:
            return {"enabled": False, "registered": False}
        revision = await asyncio.to_thread(store.notice_revision)
        registered = wakeups.register(cmd, (revision, monitor.failures))
        return {"enabled": True, "registered": registered}

    @app.get("/api/notifications")
    def notifications(
        request: Request,
        after: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0,
        before: Annotated[int | None, Query(ge=1, le=2**63 - 1)] = None,
        size: Size = 30,
    ):
        if before is not None and after:
            return problem(422)
        return {
            **store.notices(after, size, before),
            "monitor_issue": bool(monitor.error),
            "book": store.book,
            "scope": "owner"
            if authorized(request.headers.get("authorization"), token)
            else "feed",
        }

    @app.post("/api/movements/check")
    def check_movement(operation: Movement):
        try:
            return store.movement_status(operation)
        except Conflict:
            return problem(409)

    @app.post("/api/movements")
    async def movement(operation: Movement, request: Request):
        if observe:
            return problem(403)
        try:
            account = await asyncio.to_thread(monitor.store.movement, operation)
        except Conflict:
            return problem(409)
        monitor.revision += 1
        monitor.wake.set()
        monitor.delivery_wake.set()
        if "x-resale-book" in request.headers:
            return {**account, "request_id": operation.request_id, "book": store.book}
        return account

    @app.post("/api/decisions")
    async def decision(cmd: Decision | DecisionInput):
        if observe and isinstance(cmd, DecisionInput) and cmd.action == "bought":
            return problem(403)
        try:
            if isinstance(cmd, DecisionInput):
                result = await asyncio.to_thread(store.record_decision, cmd)
                monitor.revision += 1
                return result
            await asyncio.to_thread(store.decide, cmd)
        except ValueError:
            return problem(409)
        monitor.revision += 1
        monitor.wake.set()
        return {"ok": True}

    @app.post("/api/models")
    async def models(cmd: ModelChange):
        try:
            result = await asyncio.to_thread(store.change_model, cmd)
        except Conflict:
            return problem(409)
        monitor.revision += 1
        monitor.wake.set()
        return result

    scenario_lock = asyncio.Lock()

    @app.post("/api/capital")
    async def capital(data: Scenario):
        if scenario_lock.locked():
            return problem(429)
        async with scenario_lock:
            return await asyncio.to_thread(store.scenarios, data.amount)

    @app.get("/api/history/{key}")
    def history(
        key: Annotated[str, Param(pattern=r"^[a-zA-Z0-9_-]{1,80}$")],
        page: Page = 1,
        size: Size = 100,
    ):
        return monitor.store.history(key, page, size)

    @app.get("/api/sales/{key}")
    def sales(
        key: Annotated[str, Param(pattern=r"^[a-zA-Z0-9_-]{1,80}$")],
        page: Page = 1,
        size: Size = 100,
    ):
        return monitor.store.sales(key, page, size)

    @app.put("/api/settings")
    async def configure(
        cfg: Settings,
        expected: Annotated[str | None, Query(pattern=r"^[a-f0-9]{64}$")] = None,
    ):
        try:
            await monitor.configure(cfg, expected)
        except Conflict:
            return problem(409)
        return monitor.status()

    @app.post("/api/start")
    async def start():
        await monitor.start()
        return monitor.status()

    @app.post("/api/stop")
    async def stop():
        await monitor.stop()
        return monitor.status()

    @app.post("/api/scan")
    async def scan():
        if not await monitor.scan():
            return problem(409)
        return monitor.status()

    @app.get("/api/events")
    async def events():
        async def changes():
            last = None
            for tick in range(60):
                if last != monitor.revision:
                    last = monitor.revision
                    yield f"data: {last}\n\n"
                elif tick % 15 == 0:
                    yield ": keepalive\n\n"
                await asyncio.sleep(1)

        return StreamingResponse(
            changes(),
            media_type="text/event-stream",
            headers={"X-Accel-Buffering": "no"},
        )

    class SimulateRequest(Model):
        events: list[SimEvent] = Field(min_length=1, max_length=500)
        config: SimulationConfig = SimulationConfig()
        as_of: AwareDatetime | None = None
        compare: bool = Field(default=False, strict=True)

    class ModelEvalRequest(Model):
        data_scope: Scope = "personal"
        shadow: bool = Field(default=True, strict=True)
        auto_promote: bool = Field(default=False, strict=True)

    @app.get("/api/performance")
    def performance(data_scope: Scope = "personal"):
        return monitor.store.performance(data_scope=data_scope)

    @app.get("/api/inventory/analysis")
    def inventory_analysis():
        return monitor.store.inventory_analysis()

    @app.post("/api/inventory/meta")
    async def inventory_meta(meta: InventoryMetaInput):
        try:
            result = await asyncio.to_thread(monitor.store.upsert_inventory_meta, meta)
        except ValueError:
            return problem(409)
        monitor.revision += 1
        return result

    @app.post("/api/outcomes")
    async def create_outcome(data: OutcomeInput):
        try:
            result = await asyncio.to_thread(monitor.store.record_outcome, data)
            monitor.revision += 1
            return result
        except ValueError:
            return problem(409)

    @app.get("/api/models")
    def list_models(data_scope: Scope = "personal"):
        return monitor.store.models_overview(data_scope=data_scope)

    @app.post("/api/models/evaluate")
    async def evaluate_model(req: ModelEvalRequest):
        result = await asyncio.to_thread(
            monitor.store.evaluate_model,
            data_scope=req.data_scope,
            shadow=req.shadow,
            auto_promote=req.auto_promote,
        )
        monitor.revision += 1
        return result

    @app.post("/api/models/rollback")
    async def rollback_model(
        version: Annotated[str, Query(min_length=1, max_length=60)],
    ):
        try:
            result = await asyncio.to_thread(monitor.store.rollback_model, version)
            monitor.revision += 1
            return result
        except ValueError:
            return problem(404)

    @app.post("/api/models/activate")
    async def activate_model(
        version: Annotated[str, Query(min_length=1, max_length=60)],
    ):
        try:
            result = await asyncio.to_thread(monitor.store.activate_model, version)
            monitor.revision += 1
            return result
        except ValueError:
            return problem(404)

    @app.get("/api/capital/scenarios")
    async def capital_scenarios():
        if scenario_lock.locked():
            return problem(429)
        async with scenario_lock:
            return await asyncio.to_thread(store.capital_scenarios)

    @app.post("/api/simulate")
    def simulate(req: SimulateRequest | Replay):
        if isinstance(req, Replay):
            return compare(req)
        if len({e.event_id for e in req.events}) != len(req.events):
            return problem(422)
        if req.compare:
            return compare_strategies(
                req.events,
                virtual_capital=req.config.virtual_capital,
                reserve=req.config.reserve,
                config=req.config,
                as_of=req.as_of,
            )
        return simulate_chronological(req.events, req.config, as_of=req.as_of)

    @app.get("/{resource}")
    def panel_asset(resource: str):
        if resource not in PANEL_JS:
            return problem(404)
        return FileResponse(STATIC / resource, media_type="text/javascript")

    return app

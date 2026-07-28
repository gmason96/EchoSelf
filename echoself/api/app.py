"""FastAPI application factory. Serves the v1 API, provider webhooks,
the local simulator routes (local mode only), and the web app."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

from .. import PRODUCT_NAME, PRODUCT_TAGLINE, __version__
from ..config import get_settings
from ..db import create_all
from ..observability import configure_logging, log, metrics, new_request_id, request_id_var
from . import routes_account, routes_auth, routes_reminders, routes_sim, routes_webhooks

logger = logging.getLogger("echoself.api")

WEB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "web")


def create_app(*, with_worker: bool | None = None) -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    create_all()

    run_worker = settings.is_local if with_worker is None else with_worker

    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI):
        task = None
        if run_worker:
            from ..worker.runner import worker_loop

            task = asyncio.create_task(worker_loop())
            log(logger, logging.INFO, "embedded worker started")
        yield
        if task:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    app = FastAPI(
        title=f"{PRODUCT_NAME} API",
        description=PRODUCT_TAGLINE,
        version=__version__,
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id_var.set(request.headers.get("x-request-id", new_request_id()))
        response = await call_next(request)
        response.headers["x-request-id"] = request_id_var.get()
        # Baseline security headers.
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        return response

    app.include_router(routes_auth.router)
    app.include_router(routes_account.router)
    app.include_router(routes_reminders.router)
    app.include_router(routes_webhooks.router)
    if settings.is_local:
        app.include_router(routes_sim.router)

    @app.get("/v1/health")
    def health():
        return {"ok": True, "name": PRODUCT_NAME, "version": __version__, "env": settings.env}

    @app.get("/v1/metrics")
    def get_metrics():
        return metrics.snapshot()

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log(logger, logging.ERROR, "unhandled error", path=str(request.url.path), error=str(exc))
        return JSONResponse(status_code=500, content={"detail": "Internal error."})

    # ------------------------------------------------------------ web app
    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(os.path.join(WEB_DIR, "index.html"))

    @app.get("/app.js", include_in_schema=False)
    def app_js():
        return FileResponse(os.path.join(WEB_DIR, "app.js"), media_type="text/javascript")

    @app.get("/styles.css", include_in_schema=False)
    def styles():
        return FileResponse(os.path.join(WEB_DIR, "styles.css"), media_type="text/css")

    return app

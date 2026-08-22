from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text

from ..config import settings
from ..db import engine
from ..obs import RequestObsMiddleware, configure_logging, metrics_response, try_enable_otel
from .ratelimit import RateLimitMiddleware
from .routers import admin, archiver, authr, family, public


def create_app() -> FastAPI:
    configure_logging()
    app = FastAPI(title="Continuity API", version="1.0.0",
                  docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.add_middleware(RequestObsMiddleware)
    app.add_middleware(RateLimitMiddleware)
    if settings().otel_enabled:
        try_enable_otel(app)

    for r in (public.router, authr.router, family.router, archiver.router, admin.router):
        app.include_router(r)
    if settings().env == "test":
        # Test-only surface for the E2E harness; a regression test proves a
        # non-test app has zero /api/test routes.
        from .routers import testonly
        app.include_router(testonly.router)

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    def readyz() -> JSONResponse:
        try:
            with engine().connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:
            return JSONResponse({"status": "db unreachable"}, status_code=503)
        return JSONResponse({"status": "ready"})

    @app.get("/metrics", include_in_schema=False)
    def metrics():
        return metrics_response()

    return app


app = create_app()

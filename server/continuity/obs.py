"""Observability: structured logs, request ids, Prometheus metrics, optional OTel."""

from __future__ import annotations

import logging
import time
import uuid

import structlog
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

REQS = Counter("continuity_requests_total", "HTTP requests", ["route", "method", "status"])
LAT = Histogram(
    "continuity_request_seconds", "Request latency", ["route", "method"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.4, 0.8, 1.5, 3.0),
)
PIPELINE = Counter("continuity_pipeline_stages_total", "Pipeline stage outcomes",
                   ["stage", "outcome"])


def configure_logging() -> None:
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
    )


log = structlog.get_logger("continuity")


class RequestObsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        structlog.contextvars.bind_contextvars(request_id=rid, path=request.url.path)
        start = time.perf_counter()
        try:
            response: Response = await call_next(request)
        except Exception:
            log.exception("unhandled")
            REQS.labels(request.url.path, request.method, "500").inc()
            raise
        finally:
            structlog.contextvars.clear_contextvars()
        elapsed = time.perf_counter() - start
        route = request.scope.get("route")
        route_path = getattr(route, "path", request.url.path)
        REQS.labels(route_path, request.method, str(response.status_code)).inc()
        LAT.labels(route_path, request.method).observe(elapsed)
        response.headers["x-request-id"] = rid
        return response


def metrics_response() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def try_enable_otel(app) -> bool:  # pragma: no cover - optional dependency
    try:
        from opentelemetry import trace
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

        provider = TracerProvider(resource=Resource.create({"service.name": "continuity-api"}))
        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
        trace.set_tracer_provider(provider)
        FastAPIInstrumentor.instrument_app(app)
        return True
    except Exception:
        return False

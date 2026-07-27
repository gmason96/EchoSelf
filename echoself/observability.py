"""Structured logging, request correlation, redaction, and lightweight metrics.

Log lines are single-line JSON so they can be shipped to CloudWatch or any
log aggregator unchanged. Phone numbers are always masked; secrets and raw
audio are never logged.
"""

from __future__ import annotations

import json
import logging
import re
import sys
import threading
import time
import uuid
from collections import Counter
from contextvars import ContextVar
from typing import Any

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

_PHONE_RE = re.compile(r"\+\d{7,15}")  # E.164-style numbers in free text
_SECRETISH_KEYS = {"password", "token", "secret", "api_key", "authorization", "code", "audio"}
_PHONE_KEYS = {"phone", "e164", "to", "from", "to_e164", "phone_number"}


def mask_phone(e164: str | None) -> str:
    """+15551234567 -> +1•••••4567 (safe for logs and UI)."""
    if not e164:
        return ""
    digits = re.sub(r"\D", "", e164)
    if len(digits) <= 4:
        return "•••"
    return ("+" if e164.startswith("+") else "") + digits[:1] + "•" * (len(digits) - 5) + digits[-4:]


def redact(value: Any) -> Any:
    """Best-effort redaction for structured log payloads."""
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if k.lower() in _SECRETISH_KEYS:
                out[k] = "[REDACTED]"
            elif k.lower() in _PHONE_KEYS and isinstance(v, str):
                out[k] = mask_phone(v)
            else:
                out[k] = redact(v)
        return out
    if isinstance(value, list):
        return [redact(v) for v in value]
    if isinstance(value, str):
        return _PHONE_RE.sub(lambda m: mask_phone(m.group(0)), value)
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": round(time.time(), 3),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_var.get(),
        }
        extra = getattr(record, "ctx", None)
        if extra:
            payload.update(redact(extra))
        if record.exc_info and record.exc_info[0]:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    root.setLevel(level.upper())
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root.handlers = [handler]
    logging.getLogger("uvicorn.access").disabled = True


def log(logger: logging.Logger, level: int, message: str, **ctx: Any) -> None:
    logger.log(level, message, extra={"ctx": ctx})


def new_request_id() -> str:
    return uuid.uuid4().hex[:16]


class Metrics:
    """In-process counters exposed at /v1/metrics. A real deployment would
    export these to CloudWatch/Prometheus; the names are stable either way."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: Counter[str] = Counter()

    def incr(self, name: str, value: int = 1) -> None:
        with self._lock:
            self._counters[name] += value

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return dict(self._counters)


metrics = Metrics()

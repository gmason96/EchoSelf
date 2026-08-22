"""Provider wiring. `fake` (default) is the only mode that can run here —
real adapters demand credentials, which are hard-stopped."""

from __future__ import annotations

from typing import Any

from ..config import settings
from .notify import FakeNotify, NotifyProvider, TwilioSesNotify
from .objectstore import LocalEncryptedStore, ObjectStore, S3Store
from .payments import FakePayments, PaymentsProvider, StripePayments

_cache: dict[str, Any] = {}


def reset() -> None:
    _cache.clear()


def payments() -> PaymentsProvider:
    if "payments" not in _cache:
        _cache["payments"] = (StripePayments() if settings().providers == "real"
                              else FakePayments())
    return _cache["payments"]


def notify() -> NotifyProvider:
    if "notify" not in _cache:
        _cache["notify"] = (TwilioSesNotify() if settings().providers == "real"
                            else FakeNotify())
    return _cache["notify"]


def objectstore() -> ObjectStore:
    if "objectstore" not in _cache:
        _cache["objectstore"] = (S3Store() if settings().object_store == "s3"
                                 else LocalEncryptedStore())
    return _cache["objectstore"]

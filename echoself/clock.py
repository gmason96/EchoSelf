"""Clock abstraction with a demo/test offset.

All domain code calls ``clock.now(session)`` instead of ``datetime.now``.
In local mode the offset is stored in the shared ``app_state`` table so the
API process and the worker observe the same virtual time; in production the
offset endpoints are disabled and the offset is always zero.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from .config import get_settings
from .models import AppState

CLOCK_OFFSET_KEY = "clock_offset_seconds"


def real_utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def get_offset_seconds(session: Session) -> int:
    if not get_settings().is_local:
        return 0
    row = session.get(AppState, CLOCK_OFFSET_KEY)
    return int(row.value) if row and row.value else 0


def now(session: Session) -> datetime:
    """Current virtual UTC time (naive-UTC convention)."""
    return real_utcnow() + timedelta(seconds=get_offset_seconds(session))


def advance(session: Session, seconds: int) -> datetime:
    if not get_settings().is_local:
        raise PermissionError("clock control is disabled outside local mode")
    row = session.get(AppState, CLOCK_OFFSET_KEY)
    current = int(row.value) if row and row.value else 0
    if row is None:
        row = AppState(key=CLOCK_OFFSET_KEY, value="0")
        session.add(row)
    row.value = str(current + seconds)
    session.flush()
    return now(session)


def reset(session: Session) -> None:
    row = session.get(AppState, CLOCK_OFFSET_KEY)
    if row:
        row.value = "0"
        session.flush()

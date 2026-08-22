"""Database layer with tenancy GUCs.

Every ORM session carries `session.info["rls"] = (family_id | None, is_staff)`.
An event listener re-applies the GUCs at the start of EVERY transaction, so
multi-commit flows can't silently lose their tenancy scope (SET LOCAL dies at
commit; the listener resurrects it).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from .config import settings

_engine = None
_admin_engine = None


def engine():
    global _engine
    if _engine is None:
        _engine = create_engine(settings().database_url, pool_pre_ping=True,
                                pool_size=20, max_overflow=30)
        event.listen(_engine, "connect", _on_connect)
    return _engine


def admin_engine():
    """Owner-role engine: migrations, test fixtures, deletion sweeps."""
    global _admin_engine
    if _admin_engine is None:
        _admin_engine = create_engine(settings().admin_database_url, pool_pre_ping=True)
    return _admin_engine


def _on_connect(dbapi_conn, _record):  # pragma: no cover - driver-level
    with dbapi_conn.cursor() as cur:
        cur.execute("SET statement_timeout = '15s'")


@event.listens_for(Session, "after_begin")
def _apply_rls(session: Session, _transaction, connection) -> None:
    rls = session.info.get("rls")
    if not rls:
        return
    family_id, is_staff = rls
    # Direct on the Connection: the Session is mid-provisioning here and
    # session.execute() would re-enter it.
    connection.exec_driver_sql(
        "SELECT set_config('app.family_id', %s, true), "
        "set_config('app.is_staff', %s, true)",
        (str(family_id) if family_id else "", "on" if is_staff else "off"),
    )


_SessionFactory = None


def _factory() -> sessionmaker[Session]:
    global _SessionFactory
    if _SessionFactory is None:
        _SessionFactory = sessionmaker(bind=engine(), expire_on_commit=False)
    return _SessionFactory


@contextmanager
def tenant_session(family_id: uuid.UUID | str | None, *, staff: bool = False) -> Iterator[Session]:
    """A session scoped to one family (or staff-wide). The only way services
    get a session — there is deliberately no 'unscoped' public constructor."""
    s = _factory()()
    s.info["rls"] = (family_id, staff)
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


@contextmanager
def system_session() -> Iterator[Session]:
    """Staff/system scope (webhooks, pipeline workers, ops console)."""
    with tenant_session(None, staff=True) as s:
        yield s

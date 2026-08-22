from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from fastapi import Cookie, HTTPException, Request
from sqlalchemy.orm import Session

from ..db import system_session, tenant_session
from ..services.auth import AuthError, Principal, principal_from_cookie

SESSION_COOKIE = "continuity_session"


@dataclass
class Ctx:
    db: Session
    principal: Principal
    ip: str


def _principal(cookie_val: str | None) -> Principal:
    if not cookie_val:
        raise HTTPException(401, "not signed in")
    try:
        return principal_from_cookie(cookie_val)
    except AuthError as exc:
        raise HTTPException(401, str(exc)) from exc


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    return (fwd.split(",")[0].strip() if fwd
            else (request.client.host if request.client else "unknown"))


def _alive_or_401(db: Session, person_id) -> None:
    """A signed cookie outliving its person (deleted family, revoked member)
    must die at the door — the token is not the truth, the database is."""
    from ..models import Person
    if db.get(Person, person_id) is None:
        raise HTTPException(401, "session no longer valid")


def person_ctx(request: Request,
               continuity_session: str | None = Cookie(default=None)) -> Iterator[Ctx]:
    p = _principal(continuity_session)
    if p.kind != "person" or p.family_id is None:
        raise HTTPException(403, "person session required")
    with tenant_session(p.family_id) as db:
        _alive_or_401(db, p.id)
        yield Ctx(db=db, principal=p, ip=client_ip(request))


def buyer_ctx(request: Request,
              continuity_session: str | None = Cookie(default=None)) -> Iterator[Ctx]:
    p = _principal(continuity_session)
    if p.kind != "person" or p.role != "buyer" or p.family_id is None:
        raise HTTPException(403, "buyer role required")
    with tenant_session(p.family_id) as db:
        _alive_or_401(db, p.id)
        yield Ctx(db=db, principal=p, ip=client_ip(request))


def staff_ctx(request: Request,
              continuity_session: str | None = Cookie(default=None)) -> Iterator[Ctx]:
    p = _principal(continuity_session)
    if p.kind != "staff":
        raise HTTPException(403, "staff only")
    with system_session() as db:
        yield Ctx(db=db, principal=p, ip=client_ip(request))

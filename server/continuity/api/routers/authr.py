from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select

from ...config import settings
from ...db import system_session
from ...models import Person
from ...services import auth as auth_svc
from ..deps import SESSION_COOKIE, Ctx, person_ctx

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _set_cookie(response: Response, principal: auth_svc.Principal) -> None:
    response.set_cookie(
        SESSION_COOKIE, auth_svc.session_cookie_for(principal),
        max_age=settings().session_ttl_seconds, httponly=True, samesite="lax",
        secure=settings().env == "prod", path="/")


class RequestLinkIn(BaseModel):
    email: EmailStr


@router.post("/request-link", status_code=204)
def request_link(body: RequestLinkIn) -> None:
    """Always 204 — no account enumeration. A link is issued only if the
    email belongs to a known person."""
    with system_session() as db:
        people = db.execute(select(Person).where(
            Person.email == body.email.lower())).scalars().all()
        for person in people[:3]:
            auth_svc.issue_magic_link(db, person=person, purpose="archive")


class RedeemIn(BaseModel):
    token: str = Field(min_length=10, max_length=128)


class MeOut(BaseModel):
    person_id: str
    family_id: str
    role: str


@router.post("/redeem", response_model=MeOut)
def redeem(body: RedeemIn, response: Response) -> MeOut:
    with system_session() as db:
        try:
            principal = auth_svc.redeem_magic_link(db, body.token)
        except auth_svc.AuthError as exc:
            raise HTTPException(401, str(exc)) from None
    _set_cookie(response, principal)
    return MeOut(person_id=str(principal.id), family_id=str(principal.family_id),
                 role=principal.role)


class StaffLoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=200)


@router.post("/staff/login", status_code=204)
def staff_login(body: StaffLoginIn, response: Response) -> None:
    with system_session() as db:
        try:
            principal = auth_svc.staff_login(db, body.email.lower(), body.password)
        except auth_svc.AuthError as exc:
            raise HTTPException(401, str(exc)) from None
    _set_cookie(response, principal)


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me", response_model=MeOut)
def me(ctx: Ctx = Depends(person_ctx)) -> MeOut:
    return MeOut(person_id=str(ctx.principal.id), family_id=str(ctx.principal.family_id),
                 role=ctx.principal.role)

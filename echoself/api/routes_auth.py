"""Authentication endpoints: register, login, logout, me."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import CONSENT_VERSION
from ..config import get_settings
from ..db import get_db
from ..models import ConsentRecord, PhoneNumber, PhoneStatus, User, UserPreferences, VoiceProfile
from ..observability import log, mask_phone
from ..security import SESSION_COOKIE, hash_secret, issue_session_token, verify_secret
from .deps import client_ip, current_user, limit
from .schemas import LoginIn, RegisterIn, UserOut

logger = logging.getLogger("echoself.api.auth")
router = APIRouter(prefix="/v1/auth", tags=["auth"])


def _set_session(response: Response, user_id: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        issue_session_token(user_id),
        httponly=True,
        samesite="lax",
        secure=not get_settings().is_local,
        max_age=14 * 24 * 3600,
        path="/",
    )


def user_out(db: Session, user: User) -> UserOut:
    phone = db.execute(select(PhoneNumber).where(PhoneNumber.user_id == user.id)).scalar_one_or_none()
    voice = db.execute(
        select(VoiceProfile).where(
            VoiceProfile.user_id == user.id,
            VoiceProfile.status == "READY",
            VoiceProfile.deleted_at.is_(None),
        )
    ).scalars().first()
    return UserOut(
        id=user.id,
        email=user.email,
        name=user.name,
        timezone=user.timezone,
        phone_masked=mask_phone(phone.e164) if phone and phone.status != PhoneStatus.REMOVED else None,
        phone_verified=bool(phone and phone.status == PhoneStatus.VERIFIED),
        voice_ready=voice is not None,
        opted_out_all_calls=user.opted_out_all_calls,
    )


@router.post("/register", response_model=UserOut)
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    limit(request, "register", 10)
    existing = db.execute(select(User).where(User.email == body.email.lower())).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="An account with that email already exists.")
    user = User(
        email=body.email.lower(),
        name=body.name.strip(),
        password_hash=hash_secret(body.password),
        timezone=body.timezone,
    )
    db.add(user)
    db.flush()
    db.add(UserPreferences(user_id=user.id))
    db.add(ConsentRecord(
        user_id=user.id, type="TERMS", version=CONSENT_VERSION,
        ip_address=client_ip(request), user_agent=request.headers.get("user-agent", "")[:256],
    ))
    log(logger, logging.INFO, "user registered", user_id=user.id)
    _set_session(response, user.id)
    return user_out(db, user)


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    limit(request, "login", 10)
    user = db.execute(select(User).where(User.email == body.email.lower())).scalar_one_or_none()
    if user is None or user.deleted_at is not None or not verify_secret(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    _set_session(response, user.id)
    log(logger, logging.INFO, "user logged in", user_id=user.id)
    return user_out(db, user)


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return user_out(db, user)

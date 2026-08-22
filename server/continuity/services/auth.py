"""Magic links + sessions.

Magic links: single-use, hashed at rest, purpose-bound, expire in 30 min.
Sessions: signed cookie pinning (person_id, family_id, role) — the ADVERSARY
finding at M2: a person shared into two families must never carry scope
across, so family is IN the token, not looked up at request time.
Staff: argon2 password, separate cookie audience.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Family, MagicLink, Person, Staff
from ..providers.notify import OutboundMessage
from ..providers.registry import notify

_hasher = PasswordHasher()


class AuthError(Exception):
    pass


@dataclass(frozen=True)
class Principal:
    kind: str                 # person | staff
    id: uuid.UUID
    family_id: uuid.UUID | None
    role: str                 # buyer|storyteller|family|staff


def _serializer(aud: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings().secret_key, salt=f"continuity-{aud}")


def session_cookie_for(p: Principal) -> str:
    return _serializer("session").dumps(
        {"k": p.kind, "i": str(p.id), "f": str(p.family_id) if p.family_id else None,
         "r": p.role})


def principal_from_cookie(value: str) -> Principal:
    try:
        d = json.loads(json.dumps(_serializer("session").loads(
            value, max_age=settings().session_ttl_seconds)))
    except BadSignature as exc:
        raise AuthError("invalid session") from exc
    return Principal(kind=d["k"], id=uuid.UUID(d["i"]),
                     family_id=uuid.UUID(d["f"]) if d.get("f") else None, role=d["r"])


def _hash_token(tok: str) -> str:
    return hashlib.sha256(tok.encode()).hexdigest()


def issue_magic_link(db: Session, *, person: Person, purpose: str) -> str:
    """Create a link and hand it to notify(). Returns the raw token (caller
    in tests; production callers ignore it)."""
    token = secrets.token_urlsafe(32)
    db.add(MagicLink(
        family_id=person.family_id, person_id=person.id, token_hash=_hash_token(token),
        purpose=purpose,
        expires_at=datetime.now(UTC) + timedelta(
            seconds=settings().magic_link_ttl_seconds),
    ))
    db.flush()
    url = f"{settings().web_url}/auth?token={token}"
    if person.email:
        notify().send(OutboundMessage(
            channel="email", to=person.email, template=f"magic_link_{purpose}",
            subject="Your Continuity sign-in link",
            body=f"Here's your sign-in link (good for 30 minutes):\n{url}\n"
                 f"If you didn't ask for this, you can ignore it."))
    elif person.phone:
        notify().send(OutboundMessage(
            channel="sms", to=person.phone, template=f"magic_link_{purpose}",
            subject="", body=f"Continuity: your sign-in link — {url}"))
    return token


def redeem_magic_link(db: Session, token: str) -> Principal:
    """Single-use, atomically: the UPDATE claims the row; a second redeem of
    the same token finds used_at set and fails."""
    now = datetime.now(UTC)
    link = db.execute(
        select(MagicLink).where(MagicLink.token_hash == _hash_token(token))
        .with_for_update()
    ).scalar_one_or_none()
    if link is None:
        raise AuthError("unknown link")
    if link.used_at is not None:
        raise AuthError("link already used")
    if link.expires_at < now:
        raise AuthError("link expired")
    link.used_at = now
    person = db.get(Person, link.person_id)
    if person is None:
        raise AuthError("person gone")
    family = db.get(Family, person.family_id)
    if family is None or family.status == "deleted":
        raise AuthError("family unavailable")
    db.flush()
    return Principal(kind="person", id=person.id, family_id=person.family_id,
                     role=person.role)


def hash_password(pw: str) -> str:
    return _hasher.hash(pw)


def staff_login(db: Session, email: str, password: str) -> Principal:
    row = db.execute(select(Staff).where(Staff.email == email,
                                         Staff.is_active.is_(True))).scalar_one_or_none()
    if row is None:
        # Constant-ish time: hash anyway to blunt user-enumeration timing.
        _hasher.hash(password)
        raise AuthError("bad credentials")
    try:
        _hasher.verify(row.password_hash, password)
    except VerifyMismatchError as exc:
        raise AuthError("bad credentials") from exc
    return Principal(kind="staff", id=row.id, family_id=None, role="staff")

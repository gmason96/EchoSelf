"""The heirloom's reading room: stories, audio access (always audited),
sharing grants. Who listened to grandma, and when, is a family-visible fact."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..domain import rbac
from ..models import (
    Call,
    Interview,
    Person,
    Recording,
    ShareGrant,
    Story,
    Transcript,
)
from ..providers.registry import objectstore
from . import audit


class ArchiveError(Exception):
    pass


SCOPE_RANK = {"listen": 1, "read": 2, "full": 3}


def effective_scope(db: Session, person_id: uuid.UUID, role: str) -> str:
    """Buyers and storytellers hold full scope; family members hold whatever
    their (unrevoked) grant says."""
    if role in ("buyer", "storyteller"):
        return "full"
    grant = db.execute(select(ShareGrant).where(
        ShareGrant.person_id == person_id,
        ShareGrant.revoked_at.is_(None))).scalar_one_or_none()
    if grant is None:
        raise ArchiveError("no active share grant")
    return grant.scope


def require_scope(db: Session, person_id: uuid.UUID, role: str, needed: str) -> None:
    have = effective_scope(db, person_id, role)
    if SCOPE_RANK[have] < SCOPE_RANK[needed]:
        raise ArchiveError(f"requires {needed} access; you have {have}")


def visible_stories(db: Session, *, staff: bool = False) -> list[Story]:
    q = select(Story).order_by(Story.created_at)
    rows = db.execute(q).scalars().all()
    return rows if staff else [s for s in rows if s.status == "published"]


def story_audio(db: Session, story: Story, *, actor: uuid.UUID | None,
                actor_role: str, ip: str | None) -> tuple[bytes, float, float]:
    """Returns (full-session wav bytes, start_s, end_s) for the story's span.
    EVERY read lands in the audit log — the trust promise made queryable."""
    if not rbac.allowed("recording.listen", actor_role):
        raise ArchiveError("role may not listen")
    interview = db.get(Interview, story.interview_id)
    assert interview is not None
    call = db.execute(select(Call).where(
        Call.interview_id == interview.id,
        Call.disposition.in_(["completed", "hangup_mid"]))).scalars().first()
    if call is None:
        raise ArchiveError("no recorded call")
    rec = db.execute(select(Recording).where(
        Recording.call_id == call.id)).scalar_one_or_none()
    if rec is None:
        raise ArchiveError("no recording")
    audit.record(db, family_id=story.family_id,
                 actor_type="staff" if actor_role == "staff" else "person",
                 actor_id=actor, action="recording.listen",
                 object_type="story", object_id=str(story.id), ip=ip)
    data = objectstore().get(rec.object_key)
    span = story.span or {}
    return data, float(span.get("start_s", 0)), float(span.get("end_s", 0))


def grant_share(db: Session, *, granted_by: Person, name: str, email: str,
                scope: str) -> ShareGrant:
    if scope not in SCOPE_RANK:
        raise ArchiveError("scope must be listen|read|full")
    member = Person(family_id=granted_by.family_id, role="family",
                    display_name=name, email=email.lower())
    db.add(member)
    db.flush()
    grant = ShareGrant(family_id=granted_by.family_id, person_id=member.id,
                       granted_by=granted_by.id, scope=scope)
    db.add(grant)
    audit.record(db, family_id=granted_by.family_id, actor_type="person",
                 actor_id=granted_by.id, action="share.granted",
                 object_type="person", object_id=str(member.id))
    db.flush()
    return grant


def revoke_share(db: Session, *, revoked_by: Person, grant_id: uuid.UUID) -> None:
    grant = db.get(ShareGrant, grant_id)
    if grant is None or grant.revoked_at is not None:
        raise ArchiveError("no such active grant")
    grant.revoked_at = datetime.now(UTC)
    audit.record(db, family_id=grant.family_id, actor_type="person",
                 actor_id=revoked_by.id, action="share.revoked",
                 object_type="share_grant", object_id=str(grant.id))
    db.flush()


def transcript_for_story(db: Session, story: Story) -> Transcript | None:
    call = db.execute(select(Call).where(
        Call.interview_id == story.interview_id)).scalars().first()
    if call is None:
        return None
    rec = db.execute(select(Recording).where(
        Recording.call_id == call.id)).scalar_one_or_none()
    if rec is None:
        return None
    return db.execute(select(Transcript).where(
        Transcript.recording_id == rec.id)).scalar_one_or_none()

"""Family archive surface: stories, audio (audited), export, sharing,
bereavement, deletion. Mounted under /api/family alongside family.py."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select

from ...models import AuditLog, Person, Story
from ...services import archive as archive_svc
from ...services import bereavement as bereavement_svc
from ...services import deletion as deletion_svc
from ...services import export as export_svc
from ..deps import Ctx, buyer_ctx, person_ctx

router = APIRouter(prefix="/api/family", tags=["archive"])


class StoryOut(BaseModel):
    id: str
    title: str
    chapter: str
    summary: str | None
    session_n: int | None = None
    span: dict | None


class StoriesOut(BaseModel):
    scope: str
    stories: list[StoryOut]


def _me(ctx: Ctx) -> Person:
    p = ctx.db.get(Person, ctx.principal.id)
    if p is None:
        raise HTTPException(404, "person not found")
    return p


@router.get("/stories", response_model=StoriesOut)
def stories(ctx: Ctx = Depends(person_ctx)) -> StoriesOut:
    try:
        scope = archive_svc.effective_scope(ctx.db, ctx.principal.id,
                                            ctx.principal.role)
    except archive_svc.ArchiveError as exc:
        raise HTTPException(403, str(exc)) from None
    rows = archive_svc.visible_stories(ctx.db)
    return StoriesOut(scope=scope, stories=[
        StoryOut(id=str(s.id), title=s.title, chapter=s.chapter,
                 summary=s.summary, span=s.span) for s in rows])


@router.get("/stories/{story_id}/audio")
def story_audio(story_id: uuid.UUID, ctx: Ctx = Depends(person_ctx)) -> Response:
    story = ctx.db.get(Story, story_id)
    if story is None or story.status != "published":
        raise HTTPException(404, "no such story")
    try:
        archive_svc.require_scope(ctx.db, ctx.principal.id, ctx.principal.role,
                                  "listen")
        audio, start, end = archive_svc.story_audio(
            ctx.db, story, actor=ctx.principal.id,
            actor_role=ctx.principal.role, ip=ctx.ip)
    except archive_svc.ArchiveError as exc:
        raise HTTPException(403, str(exc)) from None
    return Response(audio, media_type="audio/wav",
                    headers={"X-Story-Start": str(start), "X-Story-End": str(end)})


class TranscriptOut(BaseModel):
    segments: list[dict]


@router.get("/stories/{story_id}/transcript", response_model=TranscriptOut)
def story_transcript(story_id: uuid.UUID,
                     ctx: Ctx = Depends(person_ctx)) -> TranscriptOut:
    story = ctx.db.get(Story, story_id)
    if story is None or story.status != "published":
        raise HTTPException(404, "no such story")
    try:
        archive_svc.require_scope(ctx.db, ctx.principal.id, ctx.principal.role,
                                  "read")
    except archive_svc.ArchiveError as exc:
        raise HTTPException(403, str(exc)) from None
    t = archive_svc.transcript_for_story(ctx.db, story)
    if t is None or t.status not in ("qa_pending", "approved"):
        raise HTTPException(404, "transcript not available")
    return TranscriptOut(segments=list(t.segments or []))


@router.post("/export")
def export(ctx: Ctx = Depends(person_ctx)) -> Response:
    """Free, complete, forever. Custodian may export in memorial; buyer and
    storyteller always. Family members need full scope."""
    if ctx.principal.role == "family":
        cust = bereavement_svc.custodian_id_for(ctx.db, ctx.principal.family_id)
        if cust != ctx.principal.id:
            try:
                archive_svc.require_scope(ctx.db, ctx.principal.id,
                                          ctx.principal.role, "full")
            except archive_svc.ArchiveError as exc:
                raise HTTPException(403, str(exc)) from None
    bundle = export_svc.build_export_bundle(
        ctx.db, ctx.principal.family_id, actor_id=ctx.principal.id, ip=ctx.ip)
    return Response(bundle, media_type="application/zip", headers={
        "Content-Disposition": 'attachment; filename="continuity-archive.zip"'})


class ShareIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    scope: str = Field(pattern="^(listen|read|full)$")


class ShareOut(BaseModel):
    grant_id: str
    person_id: str
    scope: str


@router.post("/share", response_model=ShareOut, status_code=201)
def share(body: ShareIn, ctx: Ctx = Depends(buyer_ctx)) -> ShareOut:
    grant = archive_svc.grant_share(ctx.db, granted_by=_me(ctx), name=body.name,
                                    email=body.email, scope=body.scope)
    return ShareOut(grant_id=str(grant.id), person_id=str(grant.person_id),
                    scope=grant.scope)


@router.post("/share/{grant_id}/revoke", status_code=204)
def revoke(grant_id: uuid.UUID, ctx: Ctx = Depends(buyer_ctx)) -> None:
    try:
        archive_svc.revoke_share(ctx.db, revoked_by=_me(ctx), grant_id=grant_id)
    except archive_svc.ArchiveError as exc:
        raise HTTPException(404, str(exc)) from None


class AuditRowOut(BaseModel):
    action: str
    actor_type: str
    at: str
    object_type: str | None


@router.get("/audit", response_model=list[AuditRowOut])
def family_audit(ctx: Ctx = Depends(buyer_ctx)) -> list[AuditRowOut]:
    """Who listened to grandma, and when. Buyer-visible by promise."""
    rows = ctx.db.execute(select(AuditLog).order_by(
        AuditLog.at.desc()).limit(200)).scalars().all()
    return [AuditRowOut(action=r.action, actor_type=r.actor_type,
                        at=r.at.isoformat(), object_type=r.object_type)
            for r in rows]


class MemorialIn(BaseModel):
    custodian_person_id: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=2000)


@router.post("/memorial", status_code=201)
def declare_memorial(body: MemorialIn,
                     ctx: Ctx = Depends(person_ctx)) -> dict[str, str]:
    if ctx.principal.role not in ("buyer", "family"):
        raise HTTPException(403, "family members declare a memorial")
    try:
        rec = bereavement_svc.declare_memorial(
            ctx.db, family_id=ctx.principal.family_id, declared_by=_me(ctx),
            custodian_id=body.custodian_person_id, notes=body.notes)
    except bereavement_svc.BereavementError as exc:
        raise HTTPException(409, str(exc)) from None
    return {"custodian_id": str(rec.custodian_id)}


class CustodyIn(BaseModel):
    new_custodian_id: uuid.UUID


@router.post("/memorial/custody", status_code=200)
def transfer_custody(body: CustodyIn,
                     ctx: Ctx = Depends(person_ctx)) -> dict[str, str]:
    try:
        rec = bereavement_svc.transfer_custody(
            ctx.db, family_id=ctx.principal.family_id, by=_me(ctx),
            new_custodian_id=body.new_custodian_id)
    except bereavement_svc.BereavementError as exc:
        raise HTTPException(403, str(exc)) from None
    return {"custodian_id": str(rec.custodian_id)}


@router.post("/deletion", status_code=201)
def request_deletion(ctx: Ctx = Depends(person_ctx)) -> dict[str, str]:
    try:
        req = deletion_svc.request_deletion(ctx.db,
                                            family_id=ctx.principal.family_id,
                                            requested_by=_me(ctx))
    except deletion_svc.DeletionError as exc:
        raise HTTPException(403, str(exc)) from None
    return {"request_id": str(req.id),
            "execute_after": req.execute_after.isoformat(),
            "message": ("Nothing is erased for seven days — change your mind "
                        "any time before then and everything stays.")}


@router.post("/deletion/cancel", status_code=204)
def cancel_deletion(ctx: Ctx = Depends(person_ctx)) -> None:
    try:
        deletion_svc.cancel_deletion(ctx.db, family_id=ctx.principal.family_id,
                                     by=_me(ctx))
    except deletion_svc.DeletionError as exc:
        raise HTTPException(404, str(exc)) from None

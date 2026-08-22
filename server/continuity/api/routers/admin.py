from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ...services import commerce
from ..deps import Ctx, staff_ctx

router = APIRouter(prefix="/api/admin", tags=["admin"])


class RefundIn(BaseModel):
    order_id: uuid.UUID
    reason: str = Field(min_length=3, max_length=500)


class RefundOut(BaseModel):
    refund_id: str
    amount_cents: int
    policy_basis: str


@router.post("/refunds", response_model=RefundOut, status_code=201)
def issue_refund(body: RefundIn, ctx: Ctx = Depends(staff_ctx)) -> RefundOut:
    try:
        r = commerce.issue_refund(ctx.db, order_id=body.order_id,
                                  staff_id=ctx.principal.id, reason=body.reason)
    except commerce.CommerceError as exc:
        raise HTTPException(422, str(exc)) from None
    return RefundOut(refund_id=str(r.id), amount_cents=r.amount_cents,
                     policy_basis=r.policy_basis)


# ── M4: state-machine controls + reminder tick ─────────────────────────

class TransitionIn(BaseModel):
    interview_id: uuid.UUID
    to_state: str = Field(max_length=30)
    reason: str = Field(min_length=3, max_length=500)


class TransitionOut(BaseModel):
    interview_id: str
    state: str


@router.post("/interviews/transition", response_model=TransitionOut)
def admin_transition(body: TransitionIn, ctx: Ctx = Depends(staff_ctx)) -> TransitionOut:
    from ...domain import statemachine as sm
    from ...models import Interview
    from ...services import scheduling
    iv = ctx.db.get(Interview, body.interview_id)
    if iv is None:
        raise HTTPException(404, "no such interview")
    try:
        scheduling.transition(ctx.db, iv, body.to_state, actor_type="staff",
                              actor_id=None, reason=body.reason)
    except sm.IllegalTransition as exc:
        raise HTTPException(409, str(exc)) from None
    return TransitionOut(interview_id=str(iv.id), state=iv.state)


class TickOut(BaseModel):
    sent: int
    suppressed: int


@router.post("/reminders/tick", response_model=TickOut)
def reminders_tick(ctx: Ctx = Depends(staff_ctx)) -> TickOut:
    from ...services import scheduling
    counts = scheduling.reminder_tick(ctx.db)
    return TickOut(sent=counts["sent"], suppressed=counts["suppressed"])


# ── M6: QA gates — transcripts, stories, artifacts ─────────────────────

class QaIn(BaseModel):
    approve: bool = True


@router.post("/transcripts/{transcript_id}/qa", status_code=200)
def transcript_qa(transcript_id: uuid.UUID, body: QaIn,
                  ctx: Ctx = Depends(staff_ctx)) -> dict[str, str]:
    from datetime import UTC, datetime
    from ...models import Transcript
    t = ctx.db.get(Transcript, transcript_id)
    if t is None or t.status != "qa_pending":
        raise HTTPException(404, "transcript not awaiting QA")
    t.status = "approved" if body.approve else "pending"
    if body.approve:
        t.approved_at = datetime.now(UTC)
        t.approved_by = ctx.principal.id
    return {"status": t.status}


@router.post("/stories/{story_id}/publish", status_code=200)
def publish_story(story_id: uuid.UUID, body: QaIn,
                  ctx: Ctx = Depends(staff_ctx)) -> dict[str, str]:
    from datetime import UTC, datetime
    from ...models import Story
    s = ctx.db.get(Story, story_id)
    if s is None or s.status not in ("draft", "qa_pending"):
        raise HTTPException(404, "story not publishable")
    if body.approve:
        s.status = "published"
        s.published_at = datetime.now(UTC)
    else:
        s.status = "draft"
    return {"status": s.status}


class ArtifactGenIn(BaseModel):
    interview_id: uuid.UUID


@router.post("/artifacts/generate", status_code=201)
def generate_artifacts(body: ArtifactGenIn,
                       ctx: Ctx = Depends(staff_ctx)) -> list[dict[str, str]]:
    from ...models import Interview
    from ...services import artifacts as artifacts_svc
    iv = ctx.db.get(Interview, body.interview_id)
    if iv is None:
        raise HTTPException(404, "no such interview")
    try:
        arts = artifacts_svc.generate_session_artifacts(ctx.db, iv)
    except artifacts_svc.ArtifactError as exc:
        raise HTTPException(422, str(exc)) from None
    return [{"artifact_id": str(a.id), "kind": a.kind, "status": a.status}
            for a in arts]


@router.post("/artifacts/{artifact_id}/qa", status_code=200)
def artifact_qa(artifact_id: uuid.UUID, body: QaIn,
                ctx: Ctx = Depends(staff_ctx)) -> dict[str, str]:
    from ...services import artifacts as artifacts_svc
    try:
        art = artifacts_svc.qa_approve(ctx.db, artifact_id,
                                       staff_id=ctx.principal.id,
                                       approve=body.approve)
    except artifacts_svc.ArtifactError as exc:
        raise HTTPException(409, str(exc)) from None
    return {"status": art.status}


@router.post("/artifacts/{artifact_id}/deliver", status_code=200)
def artifact_deliver(artifact_id: uuid.UUID,
                     ctx: Ctx = Depends(staff_ctx)) -> dict[str, str]:
    from ...services import artifacts as artifacts_svc
    try:
        art = artifacts_svc.deliver(ctx.db, artifact_id)
    except artifacts_svc.ArtifactError as exc:
        raise HTTPException(409, str(exc)) from None
    return {"status": art.status}

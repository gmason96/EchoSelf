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


# ── M7: ops console — scorecard, QA queues, consent ledger ─────────────

class GateOut(BaseModel):
    g1_demand: bool
    g2_completion: bool
    g3_momentum: bool


class ScorecardOut(BaseModel):
    purchases: int
    families_intaken: int
    session1_completed: int
    session1_completion_rate: float
    families_reached_session2: int
    gates: GateOut


@router.get("/scorecard", response_model=ScorecardOut)
def scorecard(ctx: Ctx = Depends(staff_ctx)) -> ScorecardOut:
    """SCORECARD.md formulas, computed live. Completion rate front and
    center; yellow is red — thresholds live here, not in a human's memory."""
    from sqlalchemy import func, select

    from ...domain import statemachine as sm
    from ...models import Interview, Order, Person
    db = ctx.db
    purchases = db.execute(select(func.count()).select_from(Order)
                           .where(Order.status.in_(["paid", "partially_refunded"]))
                           ).scalar() or 0
    families = db.execute(select(func.count(func.distinct(Person.family_id)))
                          .where(Person.role == "storyteller")).scalar() or 0
    s1 = db.execute(select(func.count(func.distinct(Interview.family_id)))
                    .where(Interview.n == 1,
                           Interview.state == sm.COMPLETED)).scalar() or 0
    s2 = db.execute(select(func.count(func.distinct(Interview.family_id)))
                    .where(Interview.n == 2,
                           Interview.state == sm.COMPLETED)).scalar() or 0
    rate = (s1 / families) if families else 0.0
    return ScorecardOut(
        purchases=purchases, families_intaken=families, session1_completed=s1,
        session1_completion_rate=round(rate, 3), families_reached_session2=s2,
        gates=GateOut(g1_demand=purchases >= 5,
                      g2_completion=families > 0 and rate >= 0.60,
                      g3_momentum=s2 >= 3))


class QaTranscript(BaseModel):
    id: str
    family: str
    status: str


class QaArtifact(BaseModel):
    id: str
    family: str
    kind: str
    status: str


class QaStory(BaseModel):
    id: str
    family: str
    title: str
    status: str


class FlaggedCall(BaseModel):
    id: str
    family: str
    robot_suspicion: bool
    quality_flag: str
    disposition: str | None


class QaQueuesOut(BaseModel):
    transcripts: list[QaTranscript]
    artifacts: list[QaArtifact]
    stories: list[QaStory]
    flagged_calls: list[FlaggedCall]


@router.get("/qa-queues", response_model=QaQueuesOut)
def qa_queues(ctx: Ctx = Depends(staff_ctx)) -> QaQueuesOut:
    from sqlalchemy import or_, select

    from ...models import Artifact, Call, Family, Story, Transcript
    db = ctx.db
    fam_names = {f.id: f.name for f in db.execute(select(Family)).scalars()}
    transcripts = db.execute(select(Transcript).where(
        Transcript.status == "qa_pending")).scalars().all()
    artifacts = db.execute(select(Artifact).where(
        Artifact.status.in_(["qa_pending", "approved"]))).scalars().all()
    stories = db.execute(select(Story).where(
        Story.status.in_(["draft", "qa_pending"]))).scalars().all()
    flagged = db.execute(select(Call).where(or_(
        Call.robot_suspicion.is_(True),
        Call.quality_flag != "ok",
        Call.disposition.in_(["declined_consent", "hangup_mid"])))).scalars().all()
    name = lambda fid: fam_names.get(fid, "?")  # noqa: E731
    return QaQueuesOut(
        transcripts=[QaTranscript(id=str(t.id), family=name(t.family_id),
                                  status=t.status) for t in transcripts],
        artifacts=[QaArtifact(id=str(a.id), family=name(a.family_id),
                              kind=a.kind, status=a.status) for a in artifacts],
        stories=[QaStory(id=str(s.id), family=name(s.family_id),
                         title=s.title, status=s.status) for s in stories],
        flagged_calls=[FlaggedCall(id=str(c.id), family=name(c.family_id),
                                   robot_suspicion=c.robot_suspicion,
                                   quality_flag=c.quality_flag,
                                   disposition=c.disposition) for c in flagged])


class ConsentRowOut(BaseModel):
    call_id: str
    family: str
    kind: str
    words: str | None
    at: str


@router.get("/consent-audit", response_model=list[ConsentRowOut])
def consent_audit(ctx: Ctx = Depends(staff_ctx)) -> list[ConsentRowOut]:
    """Every consent moment in the system, newest first. This view exists so
    a human can answer 'show me her yes' for any recording we hold."""
    from sqlalchemy import select

    from ...models import ConsentEvent, Family
    db = ctx.db
    fam_names = {f.id: f.name for f in db.execute(select(Family)).scalars()}
    rows = db.execute(select(ConsentEvent).order_by(
        ConsentEvent.created_at.desc()).limit(500)).scalars().all()
    return [ConsentRowOut(call_id=str(r.call_id),
                          family=fam_names.get(r.family_id, "?"),
                          kind=r.kind, words=r.transcript_text,
                          at=r.created_at.isoformat()) for r in rows]


class AuditQueryOut(BaseModel):
    action: str
    actor_type: str
    object_type: str | None
    object_id: str | None
    family: str | None
    at: str


@router.get("/audit-log", response_model=list[AuditQueryOut])
def audit_log(action: str | None = None,
              ctx: Ctx = Depends(staff_ctx)) -> list[AuditQueryOut]:
    from sqlalchemy import select

    from ...models import AuditLog, Family
    db = ctx.db
    fam_names = {f.id: f.name for f in db.execute(select(Family)).scalars()}
    q = select(AuditLog).order_by(AuditLog.at.desc()).limit(500)
    if action:
        q = q.where(AuditLog.action == action)
    rows = db.execute(q).scalars().all()
    return [AuditQueryOut(action=r.action, actor_type=r.actor_type,
                          object_type=r.object_type, object_id=r.object_id,
                          family=fam_names.get(r.family_id) if r.family_id else None,
                          at=r.at.isoformat()) for r in rows]

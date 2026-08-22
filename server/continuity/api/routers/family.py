from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from ...models import Family, Interview, Order, Person
from ...services import commerce
from ..deps import Ctx, buyer_ctx, person_ctx

router = APIRouter(prefix="/api/family", tags=["family"])


class IntakeIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    preferred_name: str = Field(default="", max_length=100)
    phone: str = Field(min_length=7, max_length=40)
    timezone: str = Field(default="America/New_York", max_length=64)
    hearing_notes: str = Field(default="", max_length=2000)
    topics_avoid: str = Field(default="", max_length=2000)
    wish_asked: str = Field(default="", max_length=4000)


class PersonOut(BaseModel):
    id: str
    role: str
    display_name: str
    preferred_name: str | None


class InterviewOut(BaseModel):
    id: str
    n: int
    state: str
    scheduled_for: str | None
    timezone: str | None


class OverviewOut(BaseModel):
    family_id: str
    family_name: str
    family_status: str
    people: list[PersonOut]
    interviews: list[InterviewOut]
    order_status: str | None


@router.post("/intake", response_model=PersonOut, status_code=201)
def intake(body: IntakeIn, ctx: Ctx = Depends(buyer_ctx)) -> PersonOut:
    assert ctx.principal.family_id is not None  # buyer_ctx guarantees
    try:
        st = commerce.submit_intake(
            ctx.db, family_id=ctx.principal.family_id, buyer_id=ctx.principal.id,
            parent=body.model_dump())
    except commerce.CommerceError as exc:
        raise HTTPException(409, str(exc)) from None
    return PersonOut(id=str(st.id), role=st.role, display_name=st.display_name,
                     preferred_name=st.preferred_name)


@router.get("/overview", response_model=OverviewOut)
def overview(ctx: Ctx = Depends(person_ctx)) -> OverviewOut:
    fam = ctx.db.get(Family, ctx.principal.family_id)
    if fam is None:
        raise HTTPException(404, "family not found")
    people = ctx.db.execute(select(Person)).scalars().all()
    interviews = ctx.db.execute(
        select(Interview).order_by(Interview.n)).scalars().all()
    order = ctx.db.execute(select(Order).order_by(Order.created_at.desc())
                           ).scalars().first()
    return OverviewOut(
        family_id=str(fam.id), family_name=fam.name, family_status=fam.status,
        people=[PersonOut(id=str(p.id), role=p.role, display_name=p.display_name,
                          preferred_name=p.preferred_name) for p in people],
        interviews=[InterviewOut(id=str(i.id), n=i.n, state=i.state,
                                 scheduled_for=i.scheduled_for.isoformat()
                                 if i.scheduled_for else None,
                                 timezone=i.timezone) for i in interviews],
        order_status=order.status if order else None,
    )


# ── M4: scheduling & handoff ────────────────────────────────────────────

class HandoffDraftOut(BaseModel):
    sms: str
    email: str
    coaching: str
    storyteller_name: str


class ScheduleIn(BaseModel):
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    time: str = Field(pattern=r"^\d{2}:\d{2}$")


def _get_interview(ctx: Ctx, interview_id: str) -> "Interview":
    from uuid import UUID
    try:
        iid = UUID(interview_id)
    except ValueError:
        raise HTTPException(404, "no such interview") from None
    iv = ctx.db.get(Interview, iid)
    if iv is None:
        raise HTTPException(404, "no such interview")
    return iv


@router.get("/handoff", response_model=HandoffDraftOut)
def handoff_draft(ctx: Ctx = Depends(buyer_ctx)) -> HandoffDraftOut:
    from ...services import handoff as handoff_svc
    try:
        return HandoffDraftOut(**handoff_svc.draft_for(ctx.db, ctx.principal.family_id))
    except Exception:
        raise HTTPException(409, "complete the intake first") from None


@router.post("/interviews/{interview_id}/handoff-sent", response_model=InterviewOut)
def handoff_sent(interview_id: str, ctx: Ctx = Depends(buyer_ctx)) -> InterviewOut:
    from ...domain import statemachine as sm
    from ...services import scheduling
    iv = _get_interview(ctx, interview_id)
    try:
        scheduling.transition(ctx.db, iv, sm.HANDOFF_SENT, actor_type="person",
                              actor_id=ctx.principal.id, reason="buyer sent warm note")
    except sm.IllegalTransition as exc:
        raise HTTPException(409, str(exc)) from None
    return InterviewOut(id=str(iv.id), n=iv.n, state=iv.state,
                        scheduled_for=None, timezone=iv.timezone)


@router.post("/interviews/{interview_id}/handoff-confirmed", response_model=InterviewOut)
def handoff_confirmed(interview_id: str, ctx: Ctx = Depends(buyer_ctx)) -> InterviewOut:
    from ...domain import statemachine as sm
    from ...services import scheduling
    iv = _get_interview(ctx, interview_id)
    try:
        scheduling.transition(ctx.db, iv, sm.HANDOFF_CONFIRMED, actor_type="person",
                              actor_id=ctx.principal.id,
                              reason="buyer confirms parent expects the call")
    except sm.IllegalTransition as exc:
        raise HTTPException(409, str(exc)) from None
    return InterviewOut(id=str(iv.id), n=iv.n, state=iv.state,
                        scheduled_for=None, timezone=iv.timezone)


@router.post("/interviews/{interview_id}/schedule", response_model=InterviewOut)
def schedule_interview(interview_id: str, body: ScheduleIn,
                       ctx: Ctx = Depends(buyer_ctx)) -> InterviewOut:
    from ...domain import statemachine as sm
    from ...services import scheduling
    iv = _get_interview(ctx, interview_id)
    try:
        scheduling.schedule(ctx.db, iv, date_str=body.date, time_str=body.time,
                            actor_type="person", actor_id=ctx.principal.id)
    except scheduling.SchedulingError as exc:
        raise HTTPException(422, str(exc)) from None
    except sm.IllegalTransition as exc:
        raise HTTPException(409, str(exc)) from None
    return InterviewOut(id=str(iv.id), n=iv.n, state=iv.state,
                        scheduled_for=iv.scheduled_for.isoformat()
                        if iv.scheduled_for else None, timezone=iv.timezone)

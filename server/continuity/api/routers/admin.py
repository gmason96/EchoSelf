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

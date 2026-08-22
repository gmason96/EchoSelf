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

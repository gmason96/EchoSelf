from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from ...db import system_session
from ...models import FunnelEvent
from ...providers.payments import SignatureError
from ...services import commerce

router = APIRouter(prefix="/api/public", tags=["public"])

FUNNEL_TYPES = {"page_view", "checkout_start", "faq_open", "intake_submitted"}


class Utm(BaseModel):
    source: str | None = Field(default=None, max_length=80)
    medium: str | None = Field(default=None, max_length=80)
    campaign: str | None = Field(default=None, max_length=80)
    content: str | None = Field(default=None, max_length=80)


class FunnelIn(BaseModel):
    type: str = Field(max_length=40)
    visitor_id: str | None = Field(default=None, max_length=64)
    path: str | None = Field(default=None, max_length=200)
    utm: Utm = Utm()


@router.post("/funnel", status_code=204)
def funnel(body: FunnelIn) -> None:
    if body.type not in FUNNEL_TYPES:
        raise HTTPException(400, "unknown event type")
    with system_session() as db:
        db.add(FunnelEvent(type=body.type, visitor_id=body.visitor_id, path=body.path,
                           utm_source=body.utm.source, utm_medium=body.utm.medium,
                           utm_campaign=body.utm.campaign, utm_content=body.utm.content))


class CheckoutIn(BaseModel):
    # extra="forbid": PAN-shaped or any unexpected field is a 422. Card data
    # must never even be *accepted* by our surfaces (PCI scope stays Stripe's).
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    name: str = Field(min_length=1, max_length=200)
    utm: Utm = Utm()


class CheckoutOut(BaseModel):
    checkout_url: str


@router.post("/checkout", response_model=CheckoutOut)
def checkout(body: CheckoutIn) -> CheckoutOut:
    with system_session() as db:
        _family, _order, url = commerce.start_checkout(
            db, buyer_email=body.email, buyer_name=body.name,
            utm=body.utm.model_dump(exclude_none=True))
    return CheckoutOut(checkout_url=url)


@router.post("/stripe/webhook")
async def stripe_webhook(request: Request) -> dict[str, str]:
    payload = await request.body()
    signature = request.headers.get("stripe-signature", "")
    try:
        with system_session() as db:
            rec = commerce.process_webhook(db, payload, signature)
    except SignatureError:
        raise HTTPException(400, "bad signature") from None
    except commerce.CommerceError as exc:
        raise HTTPException(422, str(exc)) from None
    return {"status": rec.status}

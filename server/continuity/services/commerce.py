"""Checkout, webhook processing (idempotent + divergent-replay detection),
fulfillment, and the published refund policy as executable code."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..domain import policies
from ..domain import statemachine as sm
from ..models import Family, Interview, Order, Person, Refund, WebhookEvent
from ..providers.notify import OutboundMessage
from ..providers.registry import notify, payments
from . import audit
from .auth import issue_magic_link


class CommerceError(Exception):
    pass


def start_checkout(db: Session, *, buyer_email: str, buyer_name: str,
                   utm: dict[str, str] | None = None) -> tuple[Family, Order, str]:
    """Create the tenant + pending order, return the hosted checkout URL.
    Unpaid pending orders are junk-swept after 7 days (ops job)."""
    family = Family(name=f"The {buyer_name.split()[-1] if buyer_name.strip() else 'New'} family")
    db.add(family)
    db.flush()
    buyer = Person(family_id=family.id, role="buyer",
                   display_name=buyer_name or buyer_email, email=buyer_email.lower())
    db.add(buyer)
    order = Order(family_id=family.id, amount_cents=policies.PRICE_CENTS, status="pending")
    db.add(order)
    db.flush()
    cs = payments().create_checkout(
        amount_cents=order.amount_cents,
        product_name="Continuity — Four Guided Interviews",
        description=("Four guided phone conversations with your parent. Recordings, "
                     "transcripts, and a private family archive. Scheduling within 48h; "
                     "first call within 7 days; full refund any time before session 2."),
        success_url=f"{settings().web_url}/welcome?cs={{CHECKOUT_SESSION_ID}}",
        cancel_url=f"{settings().web_url}/",
        metadata={"order_id": str(order.id), "family_id": str(family.id),
                  **{f"utm_{k}": v for k, v in (utm or {}).items() if v}},
    )
    order.stripe_checkout_id = cs.id
    db.flush()
    return family, order, cs.url


def process_webhook(db: Session, payload: bytes, signature: str) -> WebhookEvent:
    """Idempotency contract (DoD `commerce`):
    - same event id, same payload → recorded as duplicate, no side effects
    - same event id, DIFFERENT payload → flagged divergent_replay, no side effects
    - signature failures never reach this function (router verifies first)
    """
    event: dict[str, Any] = payments().verify_webhook(payload, signature)
    payload_hash = hashlib.sha256(payload).hexdigest()
    existing = db.execute(select(WebhookEvent).where(
        WebhookEvent.stripe_event_id == event["id"])).scalar_one_or_none()
    if existing is not None:
        if existing.payload_hash != payload_hash:
            existing.status = "divergent_replay"
            existing.error = "same event id replayed with different payload"
        else:
            existing.status = "duplicate" if existing.status == "duplicate" \
                else existing.status
        db.flush()
        return existing

    rec = WebhookEvent(stripe_event_id=event["id"], event_type=event.get("type", ""),
                       payload_hash=payload_hash, status="processed")
    db.add(rec)
    db.flush()
    try:
        if event.get("type") == "checkout.session.completed":
            _fulfill_paid_checkout(db, event["data"]["object"], bool(event.get("livemode")))
        rec.processed_at = datetime.now(UTC)
    except Exception as exc:
        rec.status = "error"
        rec.error = str(exc)[:500]
        db.flush()
        raise
    return rec


def _fulfill_paid_checkout(db: Session, obj: dict[str, Any], livemode: bool) -> None:
    order = db.execute(select(Order).where(
        Order.stripe_checkout_id == obj["id"])).scalar_one_or_none()
    if order is None:
        raise CommerceError(f"no order for checkout {obj['id']}")
    if order.status == "paid":
        return  # already fulfilled (webhook retry)
    if int(obj.get("amount_total") or 0) != order.amount_cents:
        raise CommerceError("amount mismatch between checkout and order")
    order.status = "paid"
    order.livemode = livemode
    order.paid_at = datetime.now(UTC)
    order.stripe_payment_intent = obj.get("payment_intent")
    buyer = db.execute(select(Person).where(
        Person.family_id == order.family_id, Person.role == "buyer")).scalar_one()
    email = (obj.get("customer_details") or {}).get("email")
    if email and not buyer.email:
        buyer.email = email.lower()
    audit.record(db, family_id=order.family_id, actor_type="system", actor_id=None,
                 action="order.paid", object_type="order", object_id=str(order.id))
    # Welcome + intake link. Expectations restated exactly as sold.
    token = issue_magic_link(db, person=buyer, purpose="intake")
    notify().send(OutboundMessage(
        channel="email", to=buyer.email or "", template="welcome_intake",
        subject="Welcome — one step before the first conversation",
        body=(f"Thank you for trusting us with this.\n\n"
              f"What happens next: we schedule within 48 hours, the first call happens "
              f"within 7 days, and you can get a full refund any time before the second "
              f"call.\n\nTell us about your parent here:\n"
              f"{settings().web_url}/welcome?token={token}\n\n"
              f"— Continuity")))


def submit_intake(db: Session, *, family_id: uuid.UUID, buyer_id: uuid.UUID,
                  parent: dict[str, str]) -> Person:
    """Post-payment intake: creates the storyteller and the four interviews.
    Authenticated by intake magic link → L-001 (fabricated intakes) is dead:
    the link pins family, the API layer pins the link."""
    order = db.execute(select(Order).where(
        Order.family_id == family_id, Order.status == "paid")).scalar_one_or_none()
    if order is None:
        raise CommerceError("no paid order for this family")
    existing = db.execute(select(Person).where(
        Person.family_id == family_id, Person.role == "storyteller")).scalar_one_or_none()
    if existing is not None:
        raise CommerceError("intake already completed")
    tz = parent.get("timezone") or "America/New_York"
    st = Person(
        family_id=family_id, role="storyteller",
        display_name=parent.get("name", "").strip() or "Storyteller",
        preferred_name=(parent.get("preferred_name") or "").strip() or None,
        phone=(parent.get("phone") or "").strip() or None,
        timezone=tz,
        hearing_notes=(parent.get("hearing_notes") or "").strip() or None,
        topics_avoid=(parent.get("topics_avoid") or "").strip() or None,
        wish_asked=(parent.get("wish_asked") or "").strip() or None,
    )
    db.add(st)
    db.flush()
    for n in range(1, policies.PACKAGE_SESSIONS + 1):
        db.add(Interview(family_id=family_id, storyteller_id=st.id, order_id=order.id,
                         n=n, state=sm.CREATED, timezone=tz))
    audit.record(db, family_id=family_id, actor_type="person", actor_id=buyer_id,
                 action="intake.completed", object_type="person", object_id=str(st.id))
    db.flush()
    return st


def completed_session_count(db: Session, family_id: uuid.UUID) -> int:
    return len(db.execute(select(Interview.id).where(
        Interview.family_id == family_id,
        Interview.state == sm.COMPLETED)).scalars().all())


def issue_refund(db: Session, *, order_id: uuid.UUID, staff_id: uuid.UUID,
                 reason: str) -> Refund:
    """The page's refund promise, executed. Amount comes from policy code —
    staff cannot type an arbitrary number."""
    order = db.get(Order, order_id)
    if order is None or order.status not in ("paid", "partially_refunded"):
        raise CommerceError("order not refundable")
    already = sum(r.amount_cents for r in db.execute(
        select(Refund).where(Refund.order_id == order_id)).scalars())
    decision = policies.refund_decision(order.amount_cents,
                                        completed_session_count(db, order.family_id),
                                        already_refunded_cents=already)
    if decision.amount_cents <= 0:
        raise CommerceError("nothing refundable under policy")
    stripe_refund_id = payments().refund(order.stripe_payment_intent or "",
                                         decision.amount_cents)
    refund = Refund(family_id=order.family_id, order_id=order.id,
                    amount_cents=decision.amount_cents, policy_basis=decision.basis,
                    reason=reason, stripe_refund_id=stripe_refund_id)
    db.add(refund)
    order.status = ("refunded"
                    if already + decision.amount_cents >= order.amount_cents
                    else "partially_refunded")
    audit.record(db, family_id=order.family_id, actor_type="staff", actor_id=staff_id,
                 action="refund.issued", object_type="order", object_id=str(order.id))
    db.flush()
    return refund

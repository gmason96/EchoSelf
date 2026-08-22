"""Payments boundary. FakePayments implements the same contract Stripe does —
including REAL signature verification (HMAC) so webhook auth is tested logic,
not a mock's shrug. StripePayments is the thin production adapter (test-mode
keys until the operator flips the env var; flipping is a hard stop)."""

from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from dataclasses import dataclass
from typing import Any, Protocol

from ..config import settings


class SignatureError(Exception):
    pass


@dataclass
class CheckoutSession:
    id: str
    url: str


class PaymentsProvider(Protocol):
    def create_checkout(self, *, amount_cents: int, product_name: str, description: str,
                        success_url: str, cancel_url: str, metadata: dict[str, str],
                        ) -> CheckoutSession: ...
    def verify_webhook(self, payload: bytes, signature: str) -> dict[str, Any]: ...
    def refund(self, payment_intent: str, amount_cents: int) -> str: ...


class FakePayments:
    def __init__(self, secret: str | None = None) -> None:
        self.secret = secret or settings().secret_key
        self.checkouts: dict[str, dict[str, Any]] = {}
        self.refunds: list[tuple[str, int]] = []

    def create_checkout(self, *, amount_cents: int, product_name: str, description: str,
                        success_url: str, cancel_url: str, metadata: dict[str, str],
                        ) -> CheckoutSession:
        cs_id = f"cs_fake_{uuid.uuid4().hex[:20]}"
        self.checkouts[cs_id] = {"amount": amount_cents, "metadata": metadata}
        return CheckoutSession(id=cs_id, url=f"https://checkout.fake.local/{cs_id}")

    def sign(self, payload: bytes) -> str:
        return hmac.new(self.secret.encode(), payload, hashlib.sha256).hexdigest()

    def verify_webhook(self, payload: bytes, signature: str) -> dict[str, Any]:
        if not hmac.compare_digest(self.sign(payload), signature):
            raise SignatureError("bad webhook signature")
        return json.loads(payload)

    def refund(self, payment_intent: str, amount_cents: int) -> str:
        self.refunds.append((payment_intent, amount_cents))
        return f"re_fake_{uuid.uuid4().hex[:16]}"

    # Test/demo helper: the event Stripe would send for a completed checkout.
    def completed_event(self, cs_id: str, *, email: str, event_id: str | None = None,
                        payment_intent: str | None = None) -> bytes:
        return json.dumps({
            "id": event_id or f"evt_fake_{uuid.uuid4().hex[:16]}",
            "type": "checkout.session.completed",
            "livemode": False,
            "data": {"object": {
                "id": cs_id,
                "payment_intent": payment_intent or f"pi_fake_{uuid.uuid4().hex[:16]}",
                "amount_total": self.checkouts.get(cs_id, {}).get("amount", 0),
                "customer_details": {"email": email},
                "metadata": self.checkouts.get(cs_id, {}).get("metadata", {}),
            }},
        }).encode()


class StripePayments:  # pragma: no cover - external service
    def __init__(self) -> None:
        import stripe

        s = settings()
        if not s.stripe_secret_key:
            raise RuntimeError("stripe key missing")
        stripe.api_key = s.stripe_secret_key
        self._stripe = stripe
        self._webhook_secret = s.stripe_webhook_secret

    def create_checkout(self, *, amount_cents: int, product_name: str, description: str,
                        success_url: str, cancel_url: str, metadata: dict[str, str],
                        ) -> CheckoutSession:
        sess = self._stripe.checkout.Session.create(
            mode="payment",
            line_items=[{"quantity": 1, "price_data": {
                "currency": "usd", "unit_amount": amount_cents,
                "product_data": {"name": product_name, "description": description}}}],
            success_url=success_url, cancel_url=cancel_url, metadata=metadata,
        )
        return CheckoutSession(id=sess.id, url=sess.url)

    def verify_webhook(self, payload: bytes, signature: str) -> dict[str, Any]:
        try:
            event = self._stripe.Webhook.construct_event(payload, signature, self._webhook_secret)
        except Exception as exc:
            raise SignatureError(str(exc)) from exc
        return dict(event)

    def refund(self, payment_intent: str, amount_cents: int) -> str:
        r = self._stripe.Refund.create(payment_intent=payment_intent, amount=amount_cents)
        return r.id

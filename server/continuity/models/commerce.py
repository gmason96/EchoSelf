from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created_at_col, uuid_pk


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[uuid.UUID] = uuid_pk()
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("families.id"), index=True)
    package: Mapped[str] = mapped_column(String(40), server_default="four_sessions")
    amount_cents: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(8), server_default="usd")
    stripe_checkout_id: Mapped[str | None] = mapped_column(String(120), unique=True)
    stripe_payment_intent: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(30), server_default="pending")
    livemode: Mapped[bool] = mapped_column(Boolean, server_default="false")
    created_at: Mapped[datetime] = created_at_col()
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Refund(Base):
    __tablename__ = "refunds"
    id: Mapped[uuid.UUID] = uuid_pk()
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("families.id"), index=True)
    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id"))
    amount_cents: Mapped[int] = mapped_column(Integer)
    policy_basis: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str | None] = mapped_column(Text)
    stripe_refund_id: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = created_at_col()


class CustodySubscription(Base):
    __tablename__ = "custody_subscriptions"
    id: Mapped[uuid.UUID] = uuid_pk()
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("families.id"), index=True)
    status: Mapped[str] = mapped_column(String(30), server_default="active")
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(120))
    started_at: Mapped[datetime] = created_at_col()
    renews_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WebhookEvent(Base):
    """Not tenant-scoped: exists before we know the family."""
    __tablename__ = "webhook_events"
    id: Mapped[uuid.UUID] = uuid_pk()
    stripe_event_id: Mapped[str] = mapped_column(String(120), unique=True)
    event_type: Mapped[str] = mapped_column(String(80))
    payload_hash: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(30))  # processed|duplicate|divergent_replay|error
    error: Mapped[str | None] = mapped_column(Text)
    received_at: Mapped[datetime] = created_at_col()
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FunnelEvent(Base):
    """Public, pre-purchase funnel. Never joined to tenant data."""
    __tablename__ = "funnel_events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = created_at_col()
    type: Mapped[str] = mapped_column(String(40))
    visitor_id: Mapped[str | None] = mapped_column(String(64))
    path: Mapped[str | None] = mapped_column(String(200))
    utm_source: Mapped[str | None] = mapped_column(String(80))
    utm_medium: Mapped[str | None] = mapped_column(String(80))
    utm_campaign: Mapped[str | None] = mapped_column(String(80))
    utm_content: Mapped[str | None] = mapped_column(String(80))
    meta: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

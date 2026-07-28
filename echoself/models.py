"""SQLAlchemy ORM entities for EchoSelf.

All timestamps are stored as UTC (naive columns, UTC by convention);
IANA timezone names are stored alongside wherever local rendering matters.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def new_id() -> str:
    return uuid.uuid4().hex


def utcnow() -> datetime:
    # Naive-UTC convention keeps SQLite/Postgres behavior identical.
    from datetime import UTC

    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


# ---------------------------------------------------------------- enums


class ReminderStatus(StrEnum):
    DRAFT = "DRAFT"
    SCHEDULED = "SCHEDULED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    SNOOZED = "SNOOZED"
    SKIPPED = "SKIPPED"
    CANCELED = "CANCELED"
    EXPIRED = "EXPIRED"
    FAILED = "FAILED"


class OccurrenceStatus(StrEnum):
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    SKIPPED = "SKIPPED"
    CANCELED = "CANCELED"
    EXPIRED = "EXPIRED"
    FAILED = "FAILED"


class CallRunStatus(StrEnum):
    QUEUED = "QUEUED"
    LEASED = "LEASED"
    DIALING = "DIALING"
    RINGING = "RINGING"
    ANSWERED = "ANSWERED"
    CONVERSING = "CONVERSING"
    COMPLETED = "COMPLETED"
    NO_ANSWER = "NO_ANSWER"
    BUSY = "BUSY"
    FAILED = "FAILED"
    CANCELED = "CANCELED"


class MotivationStyle(StrEnum):
    GENTLE = "GENTLE"
    DIRECT = "DIRECT"
    RELENTLESS = "RELENTLESS"


class PhoneStatus(StrEnum):
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    OPTED_OUT = "OPTED_OUT"
    REMOVED = "REMOVED"


class VoiceProfileStatus(StrEnum):
    ENROLLING = "ENROLLING"
    READY = "READY"
    DELETED = "DELETED"
    FAILED = "FAILED"


class ConsentType(StrEnum):
    AUTOMATED_CALLS = "AUTOMATED_CALLS"
    VOICE_CLONING = "VOICE_CLONING"
    TERMS = "TERMS"


class CommitmentStatus(StrEnum):
    OPEN = "OPEN"
    KEPT = "KEPT"
    MISSED = "MISSED"


# ---------------------------------------------------------------- entities


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), default="")
    password_hash: Mapped[str] = mapped_column(String(512))
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    opted_out_all_calls: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    phone: Mapped[PhoneNumber | None] = relationship(back_populates="user", uselist=False)
    preferences: Mapped[UserPreferences | None] = relationship(back_populates="user", uselist=False)


class PhoneNumber(Base):
    __tablename__ = "phone_numbers"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), unique=True, index=True)
    e164: Mapped[str] = mapped_column(String(20))
    country: Mapped[str] = mapped_column(String(8), default="")
    status: Mapped[str] = mapped_column(String(16), default=PhoneStatus.PENDING)
    verification_code_hash: Mapped[str | None] = mapped_column(String(512), nullable=True)
    verification_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    verification_attempts: Mapped[int] = mapped_column(Integer, default=0)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    call_consent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    consent_version: Mapped[str] = mapped_column(String(32), default="")

    user: Mapped[User] = relationship(back_populates="phone")


class VoiceProfile(Base):
    __tablename__ = "voice_profiles"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    provider: Mapped[str] = mapped_column(String(32), default="sim")
    provider_voice_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default=VoiceProfileStatus.ENROLLING)
    consented_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    sample_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class VoiceSample(Base):
    __tablename__ = "voice_samples"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    profile_id: Mapped[str] = mapped_column(ForeignKey("voice_profiles.id"), index=True)
    prompt_key: Mapped[str] = mapped_column(String(64))
    media_path: Mapped[str] = mapped_column(String(512))
    mime_type: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class UserPreferences(Base):
    __tablename__ = "user_preferences"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    motivation_style: Mapped[str] = mapped_column(String(16), default=MotivationStyle.DIRECT)
    quiet_hours_start: Mapped[str | None] = mapped_column(String(5), nullable=True)  # "22:00" local
    quiet_hours_end: Mapped[str | None] = mapped_column(String(5), nullable=True)  # "07:30" local
    default_call_offset_minutes: Mapped[int] = mapped_column(Integer, default=5)
    maximum_follow_ups: Mapped[int] = mapped_column(Integer, default=1)
    record_calls: Mapped[bool] = mapped_column(Boolean, default=False)
    store_transcripts: Mapped[bool] = mapped_column(Boolean, default=True)

    user: Mapped[User] = relationship(back_populates="preferences")


class Goal(Base):
    __tablename__ = "goals"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    reason: Mapped[str] = mapped_column(Text, default="")
    target_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Reminder(Base):
    __tablename__ = "reminders"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    goal_id: Mapped[str | None] = mapped_column(ForeignKey("goals.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    action: Mapped[str] = mapped_column(Text, default="")
    event_time: Mapped[datetime] = mapped_column(DateTime)  # UTC
    first_call_time: Mapped[datetime] = mapped_column(DateTime)  # UTC
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    recurrence_rule: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default=ReminderStatus.SCHEDULED, index=True)
    motivation_style: Mapped[str] = mapped_column(String(16), default=MotivationStyle.DIRECT)
    max_follow_ups: Mapped[int] = mapped_column(Integer, default=1)
    follow_up_minutes: Mapped[int] = mapped_column(Integer, default=10)
    priority: Mapped[str] = mapped_column(String(16), default="NORMAL")
    completion_criteria: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)  # optimistic concurrency

    __table_args__ = (Index("ix_reminders_user_status", "user_id", "status"),)


class ReminderOccurrence(Base):
    __tablename__ = "reminder_occurrences"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    reminder_id: Mapped[str] = mapped_column(ForeignKey("reminders.id"), index=True)
    occurrence_number: Mapped[int] = mapped_column(Integer, default=1)
    event_time: Mapped[datetime] = mapped_column(DateTime)  # UTC
    status: Mapped[str] = mapped_column(String(16), default=OccurrenceStatus.PENDING, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    __table_args__ = (
        UniqueConstraint("reminder_id", "occurrence_number", name="uq_occurrence_number"),
    )


class CallRun(Base):
    __tablename__ = "call_runs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    occurrence_id: Mapped[str] = mapped_column(ForeignKey("reminder_occurrences.id"), index=True)
    provider: Mapped[str] = mapped_column(String(32), default="sim")
    provider_call_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    scheduled_for: Mapped[datetime] = mapped_column(DateTime, index=True)  # UTC
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default=CallRunStatus.QUEUED, index=True)
    attempt_number: Mapped[int] = mapped_column(Integer, default=1)
    idempotency_key: Mapped[str] = mapped_column(String(128))
    lease_owner: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(32), nullable=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    failure_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    failure_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    estimated_cost_cents: Mapped[int] = mapped_column(Integer, default=0)

    # One physical dial per idempotency key, ever.
    __table_args__ = (UniqueConstraint("idempotency_key", name="uq_callrun_idempotency"),)


class CallTurn(Base):
    __tablename__ = "call_turns"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    call_run_id: Mapped[str] = mapped_column(ForeignKey("call_runs.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer, default=0)
    speaker: Mapped[str] = mapped_column(String(16))  # "assistant" | "user" | "system"
    text: Mapped[str] = mapped_column(Text)
    tool_call: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON [{name, args, result}]
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Commitment(Base):
    __tablename__ = "commitments"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    occurrence_id: Mapped[str] = mapped_column(ForeignKey("reminder_occurrences.id"), index=True)
    call_run_id: Mapped[str | None] = mapped_column(ForeignKey("call_runs.id"), nullable=True)
    statement: Mapped[str] = mapped_column(Text)
    committed_for: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default=CommitmentStatus.OPEN)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ConsentRecord(Base):
    __tablename__ = "consent_records"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    type: Mapped[str] = mapped_column(String(32))
    version: Mapped[str] = mapped_column(String(32))
    accepted_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    ip_address: Mapped[str] = mapped_column(String(64), default="")
    user_agent: Mapped[str] = mapped_column(String(256), default="")


class Integration(Base):
    __tablename__ = "integrations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    provider: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), default="DISCONNECTED")
    encrypted_credentials: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    __table_args__ = (UniqueConstraint("user_id", "provider", name="uq_integration_provider"),)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    entity_type: Mapped[str] = mapped_column(String(32), default="")
    entity_id: Mapped[str] = mapped_column(String(32), default="")
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AppState(Base):
    """Small key/value table shared by API and worker (demo clock offset,
    kill-switch overrides, reconciliation watermarks)."""

    __tablename__ = "app_state"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")


class SimCallEvent(Base):
    """Event log for the local telephony simulator (drives the browser UI)."""

    __tablename__ = "sim_call_events"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    call_run_id: Mapped[str] = mapped_column(String(32), index=True)
    event: Mapped[str] = mapped_column(String(32))
    payload: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

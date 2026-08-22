from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created_at_col, uuid_pk


class Call(Base):
    __tablename__ = "calls"
    id: Mapped[uuid.UUID] = uuid_pk()
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("families.id"), index=True)
    interview_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("interviews.id"), index=True)
    provider: Mapped[str] = mapped_column(String(20))  # twilio | sim
    provider_call_id: Mapped[str | None] = mapped_column(String(120))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    disposition: Mapped[str | None] = mapped_column(String(30))
    # completed | no_answer | hangup_mid | failed | declined_consent
    quality_flag: Mapped[str] = mapped_column(String(30), server_default="ok")
    # ok | landline_degraded | poor
    robot_suspicion: Mapped[bool] = mapped_column(Boolean, server_default="false")
    created_at: Mapped[datetime] = created_at_col()


class ConsentEvent(Base):
    """Append-only (DB trigger blocks UPDATE/DELETE — migration 0004)."""
    __tablename__ = "consent_events"
    id: Mapped[uuid.UUID] = uuid_pk()
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("families.id"), index=True)
    call_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("calls.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    # granted | declined | revoke_segment | stop_recording
    at_seconds: Mapped[float | None] = mapped_column(Numeric(10, 2))
    transcript_text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at_col()


class Recording(Base):
    """INSERT is refused by DB trigger unless a granted consent event exists
    for the call (migration 0004) — consent as architecture."""
    __tablename__ = "recordings"
    id: Mapped[uuid.UUID] = uuid_pk()
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("families.id"), index=True)
    call_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("calls.id"), unique=True)
    object_key: Mapped[str] = mapped_column(String(300))
    duration_seconds: Mapped[float | None] = mapped_column(Numeric(10, 2))
    byte_size: Mapped[int | None] = mapped_column(BigInteger)
    checksum: Mapped[str | None] = mapped_column(String(80))
    encrypted: Mapped[bool] = mapped_column(Boolean, server_default="true")
    created_at: Mapped[datetime] = created_at_col()


class Transcript(Base):
    __tablename__ = "transcripts"
    id: Mapped[uuid.UUID] = uuid_pk()
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("families.id"), index=True)
    recording_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("recordings.id"), unique=True)
    status: Mapped[str] = mapped_column(String(30), server_default="pending")
    # pending | ready | qa_pending | approved
    language: Mapped[str] = mapped_column(String(10), server_default="en")
    segments: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    full_text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at_col()
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("staff.id"))


class Redaction(Base):
    __tablename__ = "redactions"
    id: Mapped[uuid.UUID] = uuid_pk()
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("families.id"), index=True)
    transcript_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("transcripts.id"), index=True)
    start_s: Mapped[float] = mapped_column(Numeric(10, 2))
    end_s: Mapped[float] = mapped_column(Numeric(10, 2))
    reason: Mapped[str] = mapped_column(String(60))  # consent_revoked | qa
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at_col()

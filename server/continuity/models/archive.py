from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created_at_col, uuid_pk


class Story(Base):
    __tablename__ = "stories"
    id: Mapped[uuid.UUID] = uuid_pk()
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("families.id"), index=True)
    interview_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("interviews.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    chapter: Mapped[str] = mapped_column(String(40))
    # life_map | turning_points | people_places | messages_forward
    summary: Mapped[str | None] = mapped_column(Text)
    span: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # {start_s, end_s, seg_idx}
    status: Mapped[str] = mapped_column(String(30), server_default="draft")
    # draft | qa_pending | published
    created_at: Mapped[datetime] = created_at_col()
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Artifact(Base):
    __tablename__ = "artifacts"
    id: Mapped[uuid.UUID] = uuid_pk()
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("families.id"), index=True)
    interview_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("interviews.id"))
    kind: Mapped[str] = mapped_column(String(40))
    # highlight_clip | excerpt_page | trailer | full_export
    object_key: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(30), server_default="qa_pending")
    # qa_pending | approved | delivered | rejected
    qa_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("staff.id"))
    created_at: Mapped[datetime] = created_at_col()
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MemorialRecord(Base):
    __tablename__ = "memorial_records"
    id: Mapped[uuid.UUID] = uuid_pk()
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("families.id"), unique=True)
    declared_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("people.id"))
    declared_at: Mapped[datetime] = created_at_col()
    custodian_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("people.id"))
    notes: Mapped[str | None] = mapped_column(Text)


class DeletionRequest(Base):
    __tablename__ = "deletion_requests"
    id: Mapped[uuid.UUID] = uuid_pk()
    family_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("families.id"), index=True)
    requested_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("people.id"))
    requested_at: Mapped[datetime] = created_at_col()
    execute_after: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sweep_report: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

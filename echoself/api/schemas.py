"""Pydantic request/response contracts for the v1 API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

E164_RE = r"^\+[1-9]\d{6,14}$"


# ------------------------------------------------------------ auth


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=200)
    name: str = Field(default="", max_length=120)
    timezone: str = Field(default="UTC", max_length=64)

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: str) -> str:
        from zoneinfo import ZoneInfo

        ZoneInfo(v)  # raises for unknown zones
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=200)


class UserOut(BaseModel):
    id: str
    email: str
    name: str
    timezone: str
    phone_masked: str | None = None
    phone_verified: bool = False
    voice_ready: bool = False
    opted_out_all_calls: bool = False


# ------------------------------------------------------------ phone


class PhoneStartIn(BaseModel):
    e164: str = Field(pattern=E164_RE)
    country: str = Field(default="", max_length=8)


class PhoneConfirmIn(BaseModel):
    code: str = Field(min_length=4, max_length=10)
    consent_to_calls: bool


# ------------------------------------------------------------ voice


class VoiceEnrollmentStartIn(BaseModel):
    consent_to_cloning: bool


class VoiceSampleIn(BaseModel):
    prompt_key: str = Field(max_length=64)
    mime_type: Literal["audio/webm", "audio/wav", "audio/mpeg", "audio/mp4", "audio/ogg"]
    audio_base64: str


# ------------------------------------------------------------ reminders


class InterpretIn(BaseModel):
    text: str = Field(min_length=3, max_length=1000)


class AmbiguityOut(BaseModel):
    field: str
    message: str
    proposal: str | None = None


class InterpretOut(BaseModel):
    title: str
    action: str
    event_time: datetime | None
    first_call_time: datetime | None
    timezone: str
    recurrence_rule: str | None
    motivation_style: str | None
    max_follow_ups: int
    follow_up_minutes: int
    call_offset_minutes: int
    ambiguities: list[AmbiguityOut]
    confirmation_text: str


class ReminderCreateIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    action: str = Field(default="", max_length=1000)
    description: str = Field(default="", max_length=2000)
    event_time: datetime  # ISO with offset (from confirm screen)
    first_call_time: datetime
    recurrence_rule: str | None = Field(default=None, max_length=200)
    motivation_style: Literal["GENTLE", "DIRECT", "RELENTLESS"] | None = None
    max_follow_ups: int | None = Field(default=None, ge=0, le=5)
    follow_up_minutes: int = Field(default=10, ge=1, le=1440)
    goal_id: str | None = None
    priority: Literal["LOW", "NORMAL", "HIGH"] = "NORMAL"
    completion_criteria: str = Field(default="", max_length=500)


class ReminderPatchIn(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    action: str | None = Field(default=None, max_length=1000)
    description: str | None = Field(default=None, max_length=2000)
    event_time: datetime | None = None
    first_call_time: datetime | None = None
    motivation_style: Literal["GENTLE", "DIRECT", "RELENTLESS"] | None = None
    max_follow_ups: int | None = Field(default=None, ge=0, le=5)
    follow_up_minutes: int | None = Field(default=None, ge=1, le=1440)
    goal_id: str | None = None
    version: int | None = None  # optimistic concurrency check


class ReminderOut(BaseModel):
    id: str
    title: str
    action: str
    description: str
    event_time: datetime
    first_call_time: datetime
    event_time_local: str
    first_call_time_local: str
    timezone: str
    recurrence_rule: str | None
    status: str
    motivation_style: str
    max_follow_ups: int
    follow_up_minutes: int
    goal_id: str | None
    version: int
    created_at: datetime


# ------------------------------------------------------------ calls


class CallTurnOut(BaseModel):
    seq: int
    speaker: str
    text: str
    tool_calls: list[dict[str, Any]] | None = None
    latency_ms: int
    timestamp: datetime


class CallOut(BaseModel):
    id: str
    reminder_id: str
    reminder_title: str
    occurrence_id: str
    status: str
    outcome: str | None
    scheduled_for: datetime
    scheduled_for_local: str
    started_at: datetime | None
    answered_at: datetime | None
    ended_at: datetime | None
    duration_seconds: int | None
    attempt_number: int
    summary: str
    failure_code: str | None
    estimated_cost_cents: int


# ------------------------------------------------------------ goals & prefs


class GoalIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    reason: str = Field(default="", max_length=2000)
    target_date: datetime | None = None


class GoalPatchIn(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    reason: str | None = Field(default=None, max_length=2000)
    target_date: datetime | None = None
    status: Literal["ACTIVE", "DONE", "ARCHIVED"] | None = None


class PreferencesPatchIn(BaseModel):
    motivation_style: Literal["GENTLE", "DIRECT", "RELENTLESS"] | None = None
    quiet_hours_start: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    quiet_hours_end: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    clear_quiet_hours: bool = False
    default_call_offset_minutes: int | None = Field(default=None, ge=0, le=120)
    maximum_follow_ups: int | None = Field(default=None, ge=0, le=5)
    record_calls: bool | None = None
    store_transcripts: bool | None = None
    timezone: str | None = None
    opted_out_all_calls: bool | None = None

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: str | None) -> str | None:
        if v is not None:
            from zoneinfo import ZoneInfo

            ZoneInfo(v)
        return v


# ------------------------------------------------------------ sim


class SimTurnIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)

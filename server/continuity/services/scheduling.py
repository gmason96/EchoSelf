"""The kill-risk machinery. Diligence said completion is where this business
dies; every transition here is guarded, audited, and reversible-by-rebooking.

Timezone doctrine: the PARENT's wall clock is the truth. Buyers schedule in
the storyteller's zone; storage is UTC; nonexistent local times (DST spring-
forward gap) are refused, ambiguous ones (fall-back) take the first pass."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..domain import statemachine as sm
from ..models import Call, Interview, InterviewTransition, Person, Reminder
from ..providers.notify import OutboundMessage
from ..providers.registry import notify
from . import audit


class SchedulingError(Exception):
    pass


def transition(db: Session, interview: Interview, to_state: str, *,
               actor_type: str, actor_id: uuid.UUID | None,
               reason: str | None = None,
               scheduled_for: datetime | None = None, tz: str | None = None,
               now: datetime | None = None) -> Interview:
    """The only door into interview.state. Applies domain guards, records the
    transition row, updates denormalized fields."""
    has_active_call = False
    if to_state == sm.IN_PROGRESS:
        has_active_call = db.execute(select(Call.id).where(
            Call.interview_id == interview.id,
            Call.ended_at.is_(None))).first() is not None
    audio_persisted = consent_granted = False
    if to_state == sm.COMPLETED:
        from ..models import ConsentEvent, Recording  # local import: no cycle
        call_ids = db.execute(select(Call.id).where(
            Call.interview_id == interview.id)).scalars().all()
        if call_ids:
            audio_persisted = db.execute(select(Recording.id).where(
                Recording.call_id.in_(call_ids))).first() is not None
            consent_granted = db.execute(select(ConsentEvent.id).where(
                ConsentEvent.call_id.in_(call_ids),
                ConsentEvent.kind == "granted")).first() is not None
    sm.check_transition(
        interview.state, to_state,
        scheduled_for=scheduled_for if scheduled_for is not None else interview.scheduled_for,
        tz=tz or interview.timezone,
        has_active_call=has_active_call,
        audio_persisted=audio_persisted,
        consent_granted=consent_granted,
        now=now,
    )
    db.add(InterviewTransition(
        family_id=interview.family_id, interview_id=interview.id,
        from_state=interview.state, to_state=to_state,
        actor_type=actor_type, actor_id=actor_id, reason=reason))
    interview.state = to_state
    if scheduled_for is not None:
        interview.scheduled_for = scheduled_for
    if tz is not None:
        interview.timezone = tz
    if to_state == sm.COMPLETED:
        interview.completed_at = now or datetime.now(UTC)
    db.flush()
    return interview


def local_wall_to_utc(date_str: str, time_str: str, tz: str) -> datetime:
    """'2026-09-08', '10:00', 'America/Chicago' → aware UTC datetime.
    Refuses nonexistent wall times; resolves ambiguous ones to the first pass."""
    try:
        zone = ZoneInfo(tz)
    except Exception as exc:
        raise SchedulingError(f"unknown timezone {tz!r}") from exc
    try:
        naive = datetime.fromisoformat(f"{date_str}T{time_str}")
    except ValueError as exc:
        raise SchedulingError("bad date/time") from exc
    local = naive.replace(tzinfo=zone, fold=0)
    # Round-trip check: a nonexistent time (spring-forward gap) won't survive.
    if local.astimezone(UTC).astimezone(zone).replace(tzinfo=None) != naive:
        raise SchedulingError(
            f"{time_str} doesn't exist on {date_str} in {tz} (clocks spring forward)")
    return local.astimezone(UTC)


def schedule(db: Session, interview: Interview, *, date_str: str, time_str: str,
             actor_type: str, actor_id: uuid.UUID | None,
             now: datetime | None = None) -> Interview:
    """Set a session time (from handoff_confirmed or rebooking). Queues the
    reminder ladder — creation is unconditional; SENDING is flag-gated."""
    storyteller = db.get(Person, interview.storyteller_id)
    if storyteller is None:
        raise SchedulingError("storyteller missing")
    tz = storyteller.timezone
    when = local_wall_to_utc(date_str, time_str, tz)
    transition(db, interview, sm.SCHEDULED, actor_type=actor_type,
               actor_id=actor_id, scheduled_for=when, tz=tz, now=now,
               reason=f"scheduled for {date_str} {time_str} {tz}")
    # Replace any stale queued reminders for this interview.
    for r in db.execute(select(Reminder).where(
            Reminder.interview_id == interview.id,
            Reminder.state == "queued")).scalars():
        r.state = "canceled"
    due = when - timedelta(hours=24)
    if interview.n == 1:
        # Session 1: the reminder goes THROUGH the buyer (kit protocol —
        # the parent must never get a cold nudge from a stranger).
        db.add(Reminder(family_id=interview.family_id, interview_id=interview.id,
                        channel="email", template="buyer_relay_reminder", due_at=due))
    else:
        db.add(Reminder(family_id=interview.family_id, interview_id=interview.id,
                        channel="sms", template="storyteller_reminder", due_at=due))
    db.flush()
    return interview


def reminder_tick(db: Session, *, now: datetime | None = None) -> dict[str, int]:
    """Cron entry point. Flag OFF (the default) records suppression rather
    than silently skipping — the ladder's behavior is observable either way."""
    now = now or datetime.now(UTC)
    due = db.execute(select(Reminder).where(
        Reminder.state == "queued", Reminder.due_at <= now)).scalars().all()
    counts = {"sent": 0, "suppressed": 0}
    enabled = settings().reminders_enabled
    for r in due:
        interview = db.get(Interview, r.interview_id)
        if interview is None or interview.state not in (sm.SCHEDULED,):
            r.state = "canceled"
            continue
        if not enabled:
            r.state = "suppressed_flag_off"
            counts["suppressed"] += 1
        else:
            _send_reminder(db, r, interview)
            r.state = "sent"
            r.sent_at = now
            counts["sent"] += 1
        transition(db, interview, sm.REMINDED, actor_type="system", actor_id=None,
                   reason=f"reminder {r.state}", now=now)
    db.flush()
    return counts


def _send_reminder(db: Session, r: Reminder, interview: Interview) -> None:
    storyteller = db.get(Person, interview.storyteller_id)
    buyer = db.execute(select(Person).where(
        Person.family_id == interview.family_id,
        Person.role == "buyer")).scalar_one_or_none()
    name = (storyteller.preferred_name or storyteller.display_name) if storyteller else ""
    if r.template == "buyer_relay_reminder" and buyer and buyer.email:
        notify().send(OutboundMessage(
            channel="email", to=buyer.email, template=r.template,
            subject=f"Tomorrow: {name}'s first conversation",
            body=(f"Quick nudge — the first call with {name} is tomorrow. "
                  f"A text from you beats anything we could send: "
                  f"“Reminder: the interviewer calls you tomorrow. Have your "
                  f"coffee, pick up the phone, tell the good stuff.”")))
    elif storyteller and storyteller.phone:
        notify().send(OutboundMessage(
            channel="sms", to=storyteller.phone, template=r.template,
            subject="",
            body=(f"It's your Continuity interviewer — looking forward to "
                  f"tomorrow's conversation. Talk soon, {name}.")))


def mark_missed(db: Session, interview: Interview, *, actor_type: str,
                actor_id: uuid.UUID | None, reason: str) -> Interview:
    transition(db, interview, sm.MISSED, actor_type=actor_type,
               actor_id=actor_id, reason=reason)
    audit.record(db, family_id=interview.family_id, actor_type=actor_type,
                 actor_id=actor_id, action="interview.missed",
                 object_type="interview", object_id=str(interview.id))
    return interview


def start_rebooking(db: Session, interview: Interview, *, actor_type: str,
                    actor_id: uuid.UUID | None, reason: str) -> Interview:
    return transition(db, interview, sm.REBOOKING, actor_type=actor_type,
                      actor_id=actor_id, reason=reason)

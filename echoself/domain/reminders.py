"""Reminder domain service: creation, recurrence, and user-initiated actions."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from dateutil.rrule import rrulestr
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import clock
from ..models import (
    CallRun,
    CallRunStatus,
    OccurrenceStatus,
    Reminder,
    ReminderOccurrence,
    ReminderStatus,
    User,
    UserPreferences,
)
from ..observability import log, metrics
from .states import audit, transition_call_run, transition_occurrence, transition_reminder

logger = logging.getLogger("echoself.reminders")

UTC = ZoneInfo("UTC")


def to_utc_naive(dt: datetime) -> datetime:
    """Aware datetime -> project-standard naive UTC."""
    return dt.astimezone(UTC).replace(tzinfo=None)


def to_local(dt_utc_naive: datetime, tz: str) -> datetime:
    return dt_utc_naive.replace(tzinfo=UTC).astimezone(ZoneInfo(tz))


def fmt_local(dt_utc_naive: datetime, tz: str) -> str:
    return to_local(dt_utc_naive, tz).strftime("%A, %B %-d at %-I:%M %p %Z")


def create_reminder(
    session: Session,
    user: User,
    *,
    title: str,
    action: str,
    event_time_utc: datetime,
    first_call_time_utc: datetime,
    timezone: str,
    description: str = "",
    recurrence_rule: str | None = None,
    motivation_style: str | None = None,
    max_follow_ups: int | None = None,
    follow_up_minutes: int = 10,
    goal_id: str | None = None,
    priority: str = "NORMAL",
    completion_criteria: str = "",
) -> Reminder:
    prefs = session.get(UserPreferences, user.id)
    reminder = Reminder(
        user_id=user.id,
        goal_id=goal_id,
        title=title[:200],
        description=description,
        action=action,
        event_time=event_time_utc,
        first_call_time=first_call_time_utc,
        timezone=timezone,
        recurrence_rule=recurrence_rule,
        status=ReminderStatus.SCHEDULED,
        motivation_style=motivation_style or (prefs.motivation_style if prefs else "DIRECT"),
        max_follow_ups=max_follow_ups if max_follow_ups is not None
        else (prefs.maximum_follow_ups if prefs else 1),
        follow_up_minutes=follow_up_minutes,
        priority=priority,
        completion_criteria=completion_criteria,
    )
    session.add(reminder)
    session.flush()
    occurrence = ReminderOccurrence(
        reminder_id=reminder.id, occurrence_number=1, event_time=event_time_utc
    )
    session.add(occurrence)
    session.flush()
    _queue_call(session, reminder, occurrence, first_call_time_utc, attempt=1)
    audit(session, "reminder.created", user_id=user.id, entity_type="Reminder",
          entity_id=reminder.id, title=reminder.title)
    metrics.incr("reminders.created")
    log(logger, logging.INFO, "reminder created", reminder_id=reminder.id, user_id=user.id)
    return reminder


def _queue_call(
    session: Session,
    reminder: Reminder,
    occurrence: ReminderOccurrence,
    scheduled_for_utc: datetime,
    *,
    attempt: int,
) -> CallRun | None:
    """Create a QUEUED call run. The unique idempotency key means a given
    (occurrence, attempt) can only ever produce one physical dial."""
    key = f"{occurrence.id}:call:{attempt}"
    existing = session.execute(
        select(CallRun).where(CallRun.idempotency_key == key)
    ).scalar_one_or_none()
    if existing is not None:
        metrics.incr("calls.duplicate_prevented")
        return None
    run = CallRun(
        occurrence_id=occurrence.id,
        scheduled_for=scheduled_for_utc,
        attempt_number=attempt,
        idempotency_key=key,
        status=CallRunStatus.QUEUED,
    )
    session.add(run)
    session.flush()
    metrics.incr("calls.scheduled")
    return run


def call_count_for_occurrence(session: Session, occurrence_id: str) -> int:
    return len(
        session.execute(
            select(CallRun.id).where(CallRun.occurrence_id == occurrence_id)
        ).all()
    )


def cancel_outstanding_runs(session: Session, occurrence_id: str, *, reason: str) -> int:
    runs = session.execute(
        select(CallRun).where(
            CallRun.occurrence_id == occurrence_id,
            CallRun.status.in_([CallRunStatus.QUEUED, CallRunStatus.LEASED]),
        )
    ).scalars().all()
    for run in runs:
        transition_call_run(session, run, CallRunStatus.CANCELED, reason=reason)
    return len(runs)


def next_recurrence_local(reminder: Reminder, after_local: datetime) -> datetime | None:
    """Next local occurrence strictly after ``after_local`` (aware, reminder tz).
    Computing in local wall-clock time keeps 'every day at 3pm' at 3pm across
    DST transitions."""
    if not reminder.recurrence_rule:
        return None
    naive = after_local.replace(tzinfo=None)
    rule = rrulestr(f"RRULE:{reminder.recurrence_rule}", dtstart=naive)
    nxt = rule.after(naive)
    if nxt is None:
        return None
    return nxt.replace(tzinfo=ZoneInfo(reminder.timezone))


def roll_to_next_occurrence(session: Session, reminder: Reminder) -> ReminderOccurrence | None:
    """For recurring reminders: create the next occurrence and queue its call."""
    if not reminder.recurrence_rule:
        return None
    last = session.execute(
        select(ReminderOccurrence)
        .where(ReminderOccurrence.reminder_id == reminder.id)
        .order_by(ReminderOccurrence.occurrence_number.desc())
    ).scalars().first()
    last_local = to_local(last.event_time, reminder.timezone)
    next_local = next_recurrence_local(reminder, last_local)
    if next_local is None:
        return None
    offset = reminder.event_time - reminder.first_call_time
    next_event_utc = to_utc_naive(next_local)
    occurrence = ReminderOccurrence(
        reminder_id=reminder.id,
        occurrence_number=last.occurrence_number + 1,
        event_time=next_event_utc,
    )
    session.add(occurrence)
    session.flush()
    _queue_call(session, reminder, occurrence, next_event_utc - offset, attempt=1)
    if reminder.status != ReminderStatus.SCHEDULED:
        transition_reminder(session, reminder, ReminderStatus.SCHEDULED, reason="recurrence")
    return occurrence


def current_occurrence(session: Session, reminder: Reminder) -> ReminderOccurrence | None:
    return session.execute(
        select(ReminderOccurrence)
        .where(
            ReminderOccurrence.reminder_id == reminder.id,
            ReminderOccurrence.status.in_(
                [OccurrenceStatus.PENDING, OccurrenceStatus.IN_PROGRESS]
            ),
        )
        .order_by(ReminderOccurrence.occurrence_number.desc())
    ).scalars().first()


# -------------------------------------------------- user/API-initiated actions


def cancel_reminder(session: Session, reminder: Reminder, *, reason: str) -> None:
    occ = current_occurrence(session, reminder)
    if occ:
        cancel_outstanding_runs(session, occ.id, reason=reason)
        transition_occurrence(session, occ, OccurrenceStatus.CANCELED, reason=reason)
    if reminder.status != ReminderStatus.CANCELED:
        transition_reminder(session, reminder, ReminderStatus.CANCELED, reason=reason)


def complete_reminder(session: Session, reminder: Reminder, *, reason: str) -> None:
    occ = current_occurrence(session, reminder)
    if occ:
        cancel_outstanding_runs(session, occ.id, reason=reason)
        transition_occurrence(session, occ, OccurrenceStatus.COMPLETED, reason=reason)
    transition_reminder(session, reminder, ReminderStatus.COMPLETED, reason=reason)
    metrics.incr("reminders.completed")
    if reminder.recurrence_rule:
        roll_to_next_occurrence(session, reminder)


def skip_occurrence(session: Session, reminder: Reminder, *, reason: str) -> None:
    occ = current_occurrence(session, reminder)
    if occ:
        cancel_outstanding_runs(session, occ.id, reason=reason)
        transition_occurrence(session, occ, OccurrenceStatus.SKIPPED, reason=reason)
    transition_reminder(session, reminder, ReminderStatus.SKIPPED, reason=reason)
    metrics.incr("reminders.skipped")
    if reminder.recurrence_rule:
        roll_to_next_occurrence(session, reminder)


def reschedule_reminder(
    session: Session, reminder: Reminder, *, new_event_utc: datetime, reason: str
) -> None:
    occ = current_occurrence(session, reminder)
    offset = reminder.event_time - reminder.first_call_time
    reminder.event_time = new_event_utc
    reminder.first_call_time = new_event_utc - offset
    reminder.version += 1
    if occ is None:
        occ_number = 1
        occ = ReminderOccurrence(
            reminder_id=reminder.id, occurrence_number=occ_number, event_time=new_event_utc
        )
        session.add(occ)
        session.flush()
    else:
        cancel_outstanding_runs(session, occ.id, reason=reason)
        occ.event_time = new_event_utc
        if occ.status == OccurrenceStatus.IN_PROGRESS:
            transition_occurrence(session, occ, OccurrenceStatus.PENDING, reason=reason)
    attempt = call_count_for_occurrence(session, occ.id) + 1
    _queue_call(session, reminder, occ, reminder.first_call_time, attempt=attempt)
    if reminder.status not in (ReminderStatus.SCHEDULED,):
        transition_reminder(session, reminder, ReminderStatus.SCHEDULED, reason=reason)
    audit(session, "reminder.rescheduled", user_id=reminder.user_id, entity_type="Reminder",
          entity_id=reminder.id, new_event_time=new_event_utc)


def snooze_reminder(
    session: Session,
    reminder: Reminder,
    *,
    minutes: int,
    min_gap_minutes: int,
    max_calls_per_occurrence: int,
    reason: str,
) -> tuple[CallRun | None, str]:
    """Schedule a follow-up call. Returns (run, spoken/UI confirmation).
    Enforces the follow-up cap and the minimum gap between calls."""
    occ = current_occurrence(session, reminder)
    if occ is None:
        return None, "This reminder has no active occurrence to snooze."
    used = call_count_for_occurrence(session, occ.id)
    allowed = min(1 + reminder.max_follow_ups, max_calls_per_occurrence)
    if used >= allowed:
        metrics.incr("calls.follow_up_limit_hit")
        return None, (
            "I've hit the follow-up limit for this reminder, so I can't schedule another call. "
            "It stays on your list — mark it done in the app when you finish."
        )
    effective_minutes = max(minutes, min_gap_minutes)
    now = clock.now(session)
    when = now + timedelta(minutes=effective_minutes)
    run = _queue_call(session, reminder, occ, when, attempt=used + 1)
    if run is None:
        return None, "That follow-up is already scheduled."
    if occ.status == OccurrenceStatus.IN_PROGRESS:
        transition_occurrence(session, occ, OccurrenceStatus.PENDING, reason=reason)
    if reminder.status != ReminderStatus.SNOOZED:
        transition_reminder(session, reminder, ReminderStatus.SNOOZED, reason=reason)
    metrics.incr("reminders.snoozed")
    note = "" if effective_minutes == minutes else (
        f" ({minutes} was under my {min_gap_minutes}-minute minimum between calls)"
    )
    return run, (
        f"I'll call you again at {fmt_local(when, reminder.timezone)} — "
        f"that's in {effective_minutes} minutes{note}. {effective_minutes} minutes — not thirty."
    )

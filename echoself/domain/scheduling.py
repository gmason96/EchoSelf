"""Mission-critical scheduling: leases, dispatch validation, quiet hours,
retries, budgets, and reconciliation.

Durability model: jobs ARE database rows (CallRun). A worker tick leases due
rows atomically (compare-and-swap on status), validates business rules, then
dispatches through the telephony provider. Everything is idempotent:
- unique idempotency key per (occurrence, attempt)
- CAS leasing prevents two workers dialing the same run
- provider_call_id recorded before any state that could re-dispatch
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, time, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .. import clock
from ..config import get_settings
from ..models import (
    CallRun,
    CallRunStatus,
    OccurrenceStatus,
    PhoneNumber,
    PhoneStatus,
    Reminder,
    ReminderOccurrence,
    ReminderStatus,
    SimCallEvent,
    User,
    UserPreferences,
)
from ..observability import log, metrics
from ..providers import get_telephony_provider
from . import reminders as reminder_svc
from .states import audit, transition_call_run, transition_occurrence, transition_reminder

logger = logging.getLogger("echoself.scheduler")

WORKER_ID = f"worker-{uuid.uuid4().hex[:8]}"

ACTIVE_REMINDER_STATES = {
    ReminderStatus.SCHEDULED,
    ReminderStatus.SNOOZED,
    ReminderStatus.IN_PROGRESS,
}


# ---------------------------------------------------------------- quiet hours


def in_quiet_hours(prefs: UserPreferences | None, local_dt: datetime) -> bool:
    if prefs is None or not prefs.quiet_hours_start or not prefs.quiet_hours_end:
        return False
    start = time.fromisoformat(prefs.quiet_hours_start)
    end = time.fromisoformat(prefs.quiet_hours_end)
    t = local_dt.time()
    if start <= end:
        return start <= t < end
    return t >= start or t < end  # window crosses midnight


def quiet_hours_deferral(prefs: UserPreferences | None, tz: str, utc_naive: datetime) -> datetime | None:
    """If the moment falls in quiet hours, return the UTC time quiet hours end."""
    if prefs is None or not prefs.quiet_hours_start or not prefs.quiet_hours_end:
        return None
    local = reminder_svc.to_local(utc_naive, tz)
    if not in_quiet_hours(prefs, local):
        return None
    end = time.fromisoformat(prefs.quiet_hours_end)
    candidate = local.replace(hour=end.hour, minute=end.minute, second=0, microsecond=0)
    if candidate <= local:
        candidate += timedelta(days=1)
    return reminder_svc.to_utc_naive(candidate)


# ---------------------------------------------------------------- leasing


def lease_due_runs(session: Session, limit: int = 10) -> list[CallRun]:
    now = clock.now(session)
    settings = get_settings()
    due_ids = session.execute(
        select(CallRun.id)
        .where(CallRun.status == CallRunStatus.QUEUED, CallRun.scheduled_for <= now)
        .order_by(CallRun.scheduled_for)
        .limit(limit)
    ).scalars().all()
    leased: list[CallRun] = []
    for run_id in due_ids:
        # Compare-and-swap: only one worker wins the lease.
        result = session.execute(
            update(CallRun)
            .where(CallRun.id == run_id, CallRun.status == CallRunStatus.QUEUED)
            .values(
                status=CallRunStatus.LEASED,
                lease_owner=WORKER_ID,
                lease_expires_at=now + timedelta(seconds=settings.lease_seconds),
            )
        )
        if result.rowcount == 1:
            run = session.get(CallRun, run_id)
            audit(session, "call_run.leased", entity_type="CallRun", entity_id=run_id,
                  lease_owner=WORKER_ID)
            leased.append(run)
        else:
            metrics.incr("calls.duplicate_prevented")
    session.flush()
    return leased


# ---------------------------------------------------------------- dispatch


def _release(session: Session, run: CallRun, *, reason: str) -> None:
    transition_call_run(session, run, CallRunStatus.QUEUED, reason=reason)
    run.lease_owner = None
    run.lease_expires_at = None


def _fail_run(session: Session, run: CallRun, code: str, message: str) -> None:
    run.failure_code = code
    run.failure_message = message[:500]
    transition_call_run(session, run, CallRunStatus.FAILED, reason=code)
    metrics.incr("calls.failed")


def dispatch_run(session: Session, run: CallRun) -> str:
    """Validate business rules for a LEASED run, then dial. Returns a
    disposition string for logging/tests."""
    settings = get_settings()
    now = clock.now(session)
    occ = session.get(ReminderOccurrence, run.occurrence_id)
    reminder = session.get(Reminder, occ.reminder_id)
    user = session.get(User, reminder.user_id)
    prefs = session.get(UserPreferences, user.id)
    phone = session.execute(
        select(PhoneNumber).where(PhoneNumber.user_id == user.id)
    ).scalar_one_or_none()

    # 0. Global kill switch (env or app_state override).
    if settings.kill_switch:
        _release(session, run, reason="kill_switch")
        run.scheduled_for = now + timedelta(minutes=5)
        return "kill_switch"

    # 1. Reminder must still be active; occurrence must be live.
    if (
        reminder.deleted_at is not None
        or reminder.status not in ACTIVE_REMINDER_STATES
        or occ.status not in (OccurrenceStatus.PENDING, OccurrenceStatus.IN_PROGRESS)
    ):
        transition_call_run(session, run, CallRunStatus.CANCELED, reason="reminder_inactive")
        return "reminder_inactive"

    # 2. Consent + verified phone are hard requirements.
    if user.opted_out_all_calls:
        transition_call_run(session, run, CallRunStatus.CANCELED, reason="user_opted_out")
        return "user_opted_out"
    if (
        phone is None
        or phone.status != PhoneStatus.VERIFIED
        or phone.verified_at is None
        or phone.call_consent_at is None
    ):
        _fail_run(session, run, "phone_unverified", "No verified, consented phone number on file")
        _finalize_occurrence_failure(session, reminder, occ, "phone_unverified")
        return "phone_unverified"

    # 3. Quiet hours: defer, don't drop.
    deferral = quiet_hours_deferral(prefs, user.timezone, now)
    if deferral is not None:
        _release(session, run, reason="quiet_hours")
        run.scheduled_for = deferral
        metrics.incr("calls.quiet_hours_deferred")
        audit(session, "call_run.quiet_hours_deferred", user_id=user.id,
              entity_type="CallRun", entity_id=run.id, deferred_to=deferral)
        return "quiet_hours_deferred"

    # 4. Cost controls: per-user daily cap; min gap between completed calls.
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    todays_calls = session.execute(
        select(CallRun.id)
        .join(ReminderOccurrence, CallRun.occurrence_id == ReminderOccurrence.id)
        .join(Reminder, ReminderOccurrence.reminder_id == Reminder.id)
        .where(
            Reminder.user_id == user.id,
            CallRun.started_at.is_not(None),
            CallRun.started_at >= day_start,
        )
    ).scalars().all()
    if len(todays_calls) >= settings.max_calls_per_user_per_day:
        _fail_run(session, run, "daily_call_limit", "Per-user daily call limit reached")
        _finalize_occurrence_failure(session, reminder, occ, "daily_call_limit")
        return "daily_call_limit"

    last_call = session.execute(
        select(CallRun)
        .join(ReminderOccurrence, CallRun.occurrence_id == ReminderOccurrence.id)
        .join(Reminder, ReminderOccurrence.reminder_id == Reminder.id)
        .where(Reminder.user_id == user.id, CallRun.started_at.is_not(None), CallRun.id != run.id)
        .order_by(CallRun.started_at.desc())
    ).scalars().first()
    if last_call and last_call.started_at and (
        now - last_call.started_at < timedelta(minutes=settings.min_minutes_between_calls)
    ):
        _release(session, run, reason="min_gap")
        run.scheduled_for = last_call.started_at + timedelta(
            minutes=settings.min_minutes_between_calls
        )
        return "min_gap_deferred"

    # 5. Dial.
    provider = get_telephony_provider()
    run.provider = provider.name
    try:
        result = provider.dial(
            to_e164=phone.e164,
            call_run_id=run.id,
            callback_base_url=settings.public_base_url,
        )
    except Exception as exc:  # temporary provider failure -> exponential backoff
        return _retry_or_fail(session, run, reminder, occ, "provider_error", str(exc))

    if not result.accepted:
        return _retry_or_fail(
            session, run, reminder, occ, result.failure_code or "dial_rejected",
            result.failure_message or "",
        )

    run.provider_call_id = result.provider_call_id
    run.started_at = now
    transition_call_run(session, run, CallRunStatus.DIALING, reason="dispatched")
    metrics.incr("calls.dispatched")
    if occ.status == OccurrenceStatus.PENDING:
        transition_occurrence(session, occ, OccurrenceStatus.IN_PROGRESS, reason="dialing")
    if reminder.status in (ReminderStatus.SCHEDULED, ReminderStatus.SNOOZED):
        transition_reminder(session, reminder, ReminderStatus.IN_PROGRESS, reason="dialing")

    if provider.name == "sim":
        # The simulator "network" answers instantly with a ring.
        transition_call_run(session, run, CallRunStatus.RINGING, reason="sim_ring")
        session.add(SimCallEvent(call_run_id=run.id, event="ringing", payload=json.dumps({
            "reminder_title": reminder.title,
        })))
    return "dispatched"


def _retry_or_fail(
    session: Session,
    run: CallRun,
    reminder: Reminder,
    occ: ReminderOccurrence,
    code: str,
    message: str,
) -> str:
    settings = get_settings()
    now = clock.now(session)
    if run.attempt_number >= settings.dispatch_max_attempts:
        _fail_run(session, run, code, message)
        _finalize_occurrence_failure(session, reminder, occ, code)
        return "failed_permanent"
    _fail_run(session, run, code, message)
    backoff_minutes = 2 ** (run.attempt_number - 1)  # 1, 2, 4...
    reminder_svc._queue_call(
        session, reminder, occ, now + timedelta(minutes=backoff_minutes),
        attempt=run.attempt_number + 1,
    )
    metrics.incr("calls.retried")
    return "retry_scheduled"


def _finalize_occurrence_failure(
    session: Session, reminder: Reminder, occ: ReminderOccurrence, code: str
) -> None:
    if occ.status in (OccurrenceStatus.PENDING, OccurrenceStatus.IN_PROGRESS):
        transition_occurrence(session, occ, OccurrenceStatus.FAILED, reason=code)
    if reminder.status in ACTIVE_REMINDER_STATES:
        transition_reminder(session, reminder, ReminderStatus.FAILED, reason=code)
    if reminder.recurrence_rule:
        reminder_svc.roll_to_next_occurrence(session, reminder)


# ---------------------------------------------------------------- ring outcomes


def handle_unanswered(session: Session, run: CallRun, *, busy: bool) -> None:
    """No-answer / busy handling with the configured retry policy."""
    settings = get_settings()
    now = clock.now(session)
    occ = session.get(ReminderOccurrence, run.occurrence_id)
    reminder = session.get(Reminder, occ.reminder_id)
    target = CallRunStatus.BUSY if busy else CallRunStatus.NO_ANSWER
    run.ended_at = now
    transition_call_run(session, run, target, reason="ring_result")
    metrics.incr("calls.no_answer" if not busy else "calls.busy")

    used = reminder_svc.call_count_for_occurrence(session, occ.id)
    allowed = min(1 + reminder.max_follow_ups, settings.max_calls_per_occurrence)
    if used < allowed:
        delay = timedelta(minutes=settings.min_minutes_between_calls)
        reminder_svc._queue_call(session, reminder, occ, now + delay, attempt=used + 1)
        metrics.incr("calls.retried")
        return
    # Retries exhausted: this occurrence expires.
    transition_occurrence(session, occ, OccurrenceStatus.EXPIRED, reason="unanswered")
    if reminder.status in ACTIVE_REMINDER_STATES:
        transition_reminder(session, reminder, ReminderStatus.EXPIRED, reason="unanswered")
    if reminder.recurrence_rule:
        reminder_svc.roll_to_next_occurrence(session, reminder)


# ---------------------------------------------------------------- reconciliation


def reconcile(session: Session) -> dict[str, int]:
    """Periodic safety net for crashed workers, stuck calls, and races."""
    settings = get_settings()
    now = clock.now(session)
    counts = {"stale_leases": 0, "stuck_ringing": 0, "canceled_orphans": 0, "stuck_conversing": 0}

    # Expired leases -> back to QUEUED (worker died before dialing).
    stale = session.execute(
        select(CallRun).where(
            CallRun.status == CallRunStatus.LEASED, CallRun.lease_expires_at < now
        )
    ).scalars().all()
    for run in stale:
        _release(session, run, reason="lease_expired")
        counts["stale_leases"] += 1

    # DIALING/RINGING past the ring timeout -> no answer.
    ring_deadline = now - timedelta(seconds=settings.ring_timeout_seconds)
    stuck = session.execute(
        select(CallRun).where(
            CallRun.status.in_([CallRunStatus.DIALING, CallRunStatus.RINGING]),
            CallRun.started_at < ring_deadline,
        )
    ).scalars().all()
    for run in stuck:
        handle_unanswered(session, run, busy=False)
        counts["stuck_ringing"] += 1

    # Conversations past max duration -> force-complete (timeout outcome).
    from .calls import finalize_call  # local import to avoid a cycle

    talk_deadline = now - timedelta(seconds=settings.max_call_seconds)
    long_calls = session.execute(
        select(CallRun).where(
            CallRun.status.in_([CallRunStatus.ANSWERED, CallRunStatus.CONVERSING]),
            CallRun.answered_at < talk_deadline,
        )
    ).scalars().all()
    for run in long_calls:
        finalize_call(session, run, outcome="TIMEOUT", reason="max_call_duration")
        counts["stuck_conversing"] += 1

    # Queued runs whose reminder was canceled/deleted underneath them.
    orphans = session.execute(
        select(CallRun)
        .join(ReminderOccurrence, CallRun.occurrence_id == ReminderOccurrence.id)
        .join(Reminder, ReminderOccurrence.reminder_id == Reminder.id)
        .where(
            CallRun.status == CallRunStatus.QUEUED,
            Reminder.status.not_in(list(ACTIVE_REMINDER_STATES)),
        )
    ).scalars().all()
    for run in orphans:
        transition_call_run(session, run, CallRunStatus.CANCELED, reason="reminder_inactive")
        counts["canceled_orphans"] += 1

    if any(counts.values()):
        log(logger, logging.INFO, "reconciliation", **counts)
    return counts


def scheduler_tick(session: Session) -> dict[str, str]:
    """One full scheduler pass. Called by the worker loop and by tests."""
    dispositions: dict[str, str] = {}
    reconcile(session)
    for run in lease_due_runs(session):
        try:
            dispositions[run.id] = dispatch_run(session, run)
        except Exception as exc:  # keep one bad run from wedging the loop
            log(logger, logging.ERROR, "dispatch error", call_run_id=run.id, error=str(exc))
            occ = session.get(ReminderOccurrence, run.occurrence_id)
            rem = session.get(Reminder, occ.reminder_id)
            dispositions[run.id] = _retry_or_fail(session, run, rem, occ, "dispatch_error", str(exc))
    return dispositions

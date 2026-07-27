"""Reminder interpretation, CRUD, and call history endpoints."""

from __future__ import annotations

import json
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import clock
from ..db import get_db
from ..domain import reminders as reminder_svc
from ..domain.states import InvalidTransition
from ..models import (
    CallRun,
    CallTurn,
    Commitment,
    Reminder,
    ReminderOccurrence,
    User,
    UserPreferences,
)
from ..providers import get_llm_provider
from .deps import current_user
from .schemas import (
    AmbiguityOut,
    CallOut,
    CallTurnOut,
    InterpretIn,
    InterpretOut,
    ReminderCreateIn,
    ReminderOut,
    ReminderPatchIn,
)

logger = logging.getLogger("echoself.api.reminders")
router = APIRouter(prefix="/v1", tags=["reminders"])


def _reminder_out(r: Reminder) -> ReminderOut:
    return ReminderOut(
        id=r.id, title=r.title, action=r.action, description=r.description,
        event_time=r.event_time, first_call_time=r.first_call_time,
        event_time_local=reminder_svc.fmt_local(r.event_time, r.timezone),
        first_call_time_local=reminder_svc.fmt_local(r.first_call_time, r.timezone),
        timezone=r.timezone, recurrence_rule=r.recurrence_rule, status=r.status,
        motivation_style=r.motivation_style, max_follow_ups=r.max_follow_ups,
        follow_up_minutes=r.follow_up_minutes, goal_id=r.goal_id, version=r.version,
        created_at=r.created_at,
    )


def _owned_reminder(db: Session, user: User, reminder_id: str) -> Reminder:
    reminder = db.get(Reminder, reminder_id)
    if reminder is None or reminder.user_id != user.id or reminder.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Reminder not found.")
    return reminder


@router.post("/reminders/interpret", response_model=InterpretOut)
def interpret_reminder(body: InterpretIn,
                       user: User = Depends(current_user), db: Session = Depends(get_db)):
    prefs = db.get(UserPreferences, user.id)
    result = get_llm_provider().interpret_reminder(
        text=body.text,
        timezone=user.timezone,
        now_utc=clock.now(db),
        default_offset_minutes=prefs.default_call_offset_minutes if prefs else 5,
        default_style=prefs.motivation_style if prefs else "DIRECT",
    )
    return InterpretOut(
        title=result.title,
        action=result.action,
        event_time=result.event_time,
        first_call_time=result.first_call_time,
        timezone=result.timezone,
        recurrence_rule=result.recurrence_rule,
        motivation_style=result.motivation_style,
        max_follow_ups=result.max_follow_ups,
        follow_up_minutes=result.follow_up_minutes,
        call_offset_minutes=result.call_offset_minutes,
        ambiguities=[AmbiguityOut(field=a.field, message=a.message, proposal=a.proposal)
                     for a in result.ambiguities],
        confirmation_text=result.confirmation_text,
    )


@router.post("/reminders", response_model=ReminderOut, status_code=201)
def create_reminder(body: ReminderCreateIn,
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.event_time.tzinfo is None or body.first_call_time.tzinfo is None:
        raise HTTPException(status_code=400, detail="Times must include a timezone offset.")
    event_utc = reminder_svc.to_utc_naive(body.event_time)
    call_utc = reminder_svc.to_utc_naive(body.first_call_time)
    now = clock.now(db)
    if call_utc > event_utc:
        raise HTTPException(status_code=400, detail="The call time must not be after the event time.")
    if event_utc <= now:
        raise HTTPException(status_code=400, detail="That time is in the past.")
    if body.goal_id is not None:
        from ..models import Goal

        goal = db.get(Goal, body.goal_id)
        if goal is None or goal.user_id != user.id:
            raise HTTPException(status_code=404, detail="Goal not found.")
    reminder = reminder_svc.create_reminder(
        db, user,
        title=body.title, action=body.action, description=body.description,
        event_time_utc=event_utc, first_call_time_utc=call_utc, timezone=user.timezone,
        recurrence_rule=body.recurrence_rule, motivation_style=body.motivation_style,
        max_follow_ups=body.max_follow_ups, follow_up_minutes=body.follow_up_minutes,
        goal_id=body.goal_id, priority=body.priority,
        completion_criteria=body.completion_criteria,
    )
    return _reminder_out(reminder)


@router.get("/reminders", response_model=list[ReminderOut])
def list_reminders(status: str | None = None,
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = select(Reminder).where(Reminder.user_id == user.id, Reminder.deleted_at.is_(None))
    if status:
        query = query.where(Reminder.status.in_(status.split(",")))
    rows = db.execute(query.order_by(Reminder.first_call_time)).scalars().all()
    return [_reminder_out(r) for r in rows]


@router.get("/reminders/{reminder_id}", response_model=ReminderOut)
def get_reminder(reminder_id: str,
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _reminder_out(_owned_reminder(db, user, reminder_id))


@router.patch("/reminders/{reminder_id}", response_model=ReminderOut)
def patch_reminder(reminder_id: str, body: ReminderPatchIn,
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    reminder = _owned_reminder(db, user, reminder_id)
    if body.version is not None and body.version != reminder.version:
        raise HTTPException(status_code=409, detail="Reminder was modified elsewhere — reload it.")
    for field in ("title", "action", "description", "motivation_style",
                  "max_follow_ups", "follow_up_minutes"):
        value = getattr(body, field)
        if value is not None:
            setattr(reminder, field, value)
    if body.goal_id is not None:
        reminder.goal_id = body.goal_id or None
    if body.event_time is not None:
        if body.event_time.tzinfo is None:
            raise HTTPException(status_code=400, detail="event_time must include a timezone offset.")
        new_event = reminder_svc.to_utc_naive(body.event_time)
        if new_event <= clock.now(db):
            raise HTTPException(status_code=400, detail="That time is in the past.")
        reminder_svc.reschedule_reminder(db, reminder, new_event_utc=new_event, reason="api_edit")
    reminder.version += 1
    return _reminder_out(reminder)


@router.post("/reminders/{reminder_id}/cancel", response_model=ReminderOut)
def cancel_reminder(reminder_id: str,
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    reminder = _owned_reminder(db, user, reminder_id)
    try:
        reminder_svc.cancel_reminder(db, reminder, reason="api_cancel")
    except InvalidTransition:
        raise HTTPException(status_code=409, detail=f"Cannot cancel a {reminder.status} reminder.") \
            from None
    return _reminder_out(reminder)


@router.post("/reminders/{reminder_id}/complete", response_model=ReminderOut)
def complete_reminder(reminder_id: str,
                      user: User = Depends(current_user), db: Session = Depends(get_db)):
    reminder = _owned_reminder(db, user, reminder_id)
    try:
        reminder_svc.complete_reminder(db, reminder, reason="api_complete")
    except InvalidTransition:
        raise HTTPException(status_code=409, detail=f"Cannot complete a {reminder.status} reminder.") \
            from None
    return _reminder_out(reminder)


@router.delete("/reminders/{reminder_id}")
def delete_reminder(reminder_id: str,
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    reminder = _owned_reminder(db, user, reminder_id)
    if reminder.status in ("SCHEDULED", "SNOOZED", "IN_PROGRESS", "DRAFT"):
        reminder_svc.cancel_reminder(db, reminder, reason="api_delete")
    reminder.deleted_at = clock.now(db)
    return {"ok": True}


# ---------------------------------------------------------------- calls


def _call_out(db: Session, run: CallRun) -> CallOut:
    occ = db.get(ReminderOccurrence, run.occurrence_id)
    reminder = db.get(Reminder, occ.reminder_id)
    duration = None
    if run.answered_at and run.ended_at:
        duration = int((run.ended_at - run.answered_at).total_seconds())
    return CallOut(
        id=run.id, reminder_id=reminder.id, reminder_title=reminder.title,
        occurrence_id=occ.id, status=run.status, outcome=run.outcome,
        scheduled_for=run.scheduled_for,
        scheduled_for_local=reminder_svc.fmt_local(run.scheduled_for, reminder.timezone),
        started_at=run.started_at, answered_at=run.answered_at, ended_at=run.ended_at,
        duration_seconds=duration, attempt_number=run.attempt_number,
        summary=run.summary, failure_code=run.failure_code,
        estimated_cost_cents=run.estimated_cost_cents,
    )


def _owned_run(db: Session, user: User, call_id: str) -> CallRun:
    run = db.get(CallRun, call_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Call not found.")
    occ = db.get(ReminderOccurrence, run.occurrence_id)
    reminder = db.get(Reminder, occ.reminder_id)
    if reminder.user_id != user.id:
        raise HTTPException(status_code=404, detail="Call not found.")
    return run


@router.get("/calls", response_model=list[CallOut])
def list_calls(user: User = Depends(current_user), db: Session = Depends(get_db)):
    runs = db.execute(
        select(CallRun)
        .join(ReminderOccurrence, CallRun.occurrence_id == ReminderOccurrence.id)
        .join(Reminder, ReminderOccurrence.reminder_id == Reminder.id)
        .where(Reminder.user_id == user.id)
        .order_by(CallRun.scheduled_for.desc())
        .limit(200)
    ).scalars().all()
    return [_call_out(db, run) for run in runs]


@router.get("/calls/{call_id}", response_model=CallOut)
def get_call(call_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _call_out(db, _owned_run(db, user, call_id))


@router.get("/calls/{call_id}/transcript", response_model=list[CallTurnOut])
def get_transcript(call_id: str,
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    run = _owned_run(db, user, call_id)
    turns = db.execute(
        select(CallTurn).where(CallTurn.call_run_id == run.id).order_by(CallTurn.seq)
    ).scalars().all()
    return [
        CallTurnOut(
            seq=t.seq, speaker=t.speaker, text=t.text,
            tool_calls=json.loads(t.tool_call) if t.tool_call else None,
            latency_ms=t.latency_ms, timestamp=t.timestamp,
        )
        for t in turns
    ]


@router.get("/commitments")
def list_commitments(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Commitment, Reminder.title)
        .join(ReminderOccurrence, Commitment.occurrence_id == ReminderOccurrence.id)
        .join(Reminder, ReminderOccurrence.reminder_id == Reminder.id)
        .where(Reminder.user_id == user.id)
        .order_by(Commitment.created_at.desc())
        .limit(100)
    ).all()
    return [{"id": c.id, "statement": c.statement, "status": c.status,
             "reminder_title": title, "created_at": c.created_at} for c, title in rows]


@router.get("/dashboard")
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    now = clock.now(db)
    next_run = db.execute(
        select(CallRun)
        .join(ReminderOccurrence, CallRun.occurrence_id == ReminderOccurrence.id)
        .join(Reminder, ReminderOccurrence.reminder_id == Reminder.id)
        .where(Reminder.user_id == user.id, CallRun.status == "QUEUED")
        .order_by(CallRun.scheduled_for)
    ).scalars().first()
    reminders = db.execute(
        select(Reminder).where(Reminder.user_id == user.id, Reminder.deleted_at.is_(None))
    ).scalars().all()
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    todays = [r for r in reminders
              if day_start <= r.event_time < day_start.replace(hour=23, minute=59, second=59)]
    terminal = [r for r in reminders if r.status in ("COMPLETED", "SKIPPED", "EXPIRED", "FAILED")]
    completed = [r for r in reminders if r.status == "COMPLETED"]
    recent = db.execute(
        select(CallRun)
        .join(ReminderOccurrence, CallRun.occurrence_id == ReminderOccurrence.id)
        .join(Reminder, ReminderOccurrence.reminder_id == Reminder.id)
        .where(Reminder.user_id == user.id, CallRun.ended_at.is_not(None))
        .order_by(CallRun.ended_at.desc())
        .limit(5)
    ).scalars().all()
    return {
        "server_time_utc": now.isoformat() + "Z",
        "next_call": _call_out(db, next_run) if next_run else None,
        "todays_reminders": [_reminder_out(r) for r in todays],
        "completion_rate": round(len(completed) / len(terminal), 2) if terminal else None,
        "recent_calls": [_call_out(db, r) for r in recent],
    }

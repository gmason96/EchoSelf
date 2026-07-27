"""Local-mode endpoints: browser call simulator and demo clock.

These routes are only mounted when ECHOSELF_ENV != production. The simulator
does NOT bypass domain logic — answering and speaking go through the same
answer_call / user_turn orchestrator used by real telephony webhooks.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import clock
from ..db import get_db
from ..domain import calls as call_svc
from ..domain import scheduling
from ..models import CallRun, CallRunStatus, Reminder, ReminderOccurrence, User
from ..observability import log
from .deps import current_user

logger = logging.getLogger("echoself.api.sim")
router = APIRouter(prefix="/v1", tags=["local-simulator"])


def _owned_run(db: Session, user: User, call_id: str) -> CallRun:
    run = db.get(CallRun, call_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Call not found.")
    occ = db.get(ReminderOccurrence, run.occurrence_id)
    reminder = db.get(Reminder, occ.reminder_id)
    if reminder.user_id != user.id:
        raise HTTPException(status_code=404, detail="Call not found.")
    return run


@router.get("/sim/incoming")
def incoming_call(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The browser 'phone' polls this to see if EchoSelf is calling."""
    run = db.execute(
        select(CallRun)
        .join(ReminderOccurrence, CallRun.occurrence_id == ReminderOccurrence.id)
        .join(Reminder, ReminderOccurrence.reminder_id == Reminder.id)
        .where(
            Reminder.user_id == user.id,
            CallRun.status.in_([CallRunStatus.RINGING, CallRunStatus.CONVERSING]),
        )
        .order_by(CallRun.scheduled_for)
    ).scalars().first()
    if run is None:
        return {"ringing": False, "active": None}
    occ = db.get(ReminderOccurrence, run.occurrence_id)
    reminder = db.get(Reminder, occ.reminder_id)
    return {
        "ringing": run.status == CallRunStatus.RINGING,
        "active": {
            "call_id": run.id,
            "status": run.status,
            "reminder_title": reminder.title,
            "attempt_number": run.attempt_number,
        },
    }


@router.post("/sim/calls/{call_id}/answer")
def answer(call_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    run = _owned_run(db, user, call_id)
    try:
        return call_svc.answer_call(db, run)
    except call_svc.CallStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


class TurnIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


@router.post("/sim/calls/{call_id}/turn")
def turn(call_id: str, body: TurnIn,
         user: User = Depends(current_user), db: Session = Depends(get_db)):
    run = _owned_run(db, user, call_id)
    try:
        return call_svc.user_turn(db, run, body.text)
    except call_svc.CallStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


@router.post("/sim/calls/{call_id}/hangup")
def hangup(call_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """User hangs up mid-conversation without a decision."""
    run = _owned_run(db, user, call_id)
    if run.status not in (CallRunStatus.ANSWERED, CallRunStatus.CONVERSING):
        raise HTTPException(status_code=409, detail=f"call is {run.status}")
    call_svc.finalize_call(db, run, outcome=run.outcome or "NO_DECISION", reason="user_hangup")
    return {"ok": True, "outcome": run.outcome}


@router.post("/sim/calls/{call_id}/decline")
def decline(call_id: str, busy: bool = False,
            user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Simulate busy (decline) or no-answer (let it ring out)."""
    run = _owned_run(db, user, call_id)
    if run.status not in (CallRunStatus.DIALING, CallRunStatus.RINGING):
        raise HTTPException(status_code=409, detail=f"call is {run.status}")
    scheduling.handle_unanswered(db, run, busy=busy)
    return {"ok": True, "status": run.status}


# ---------------------------------------------------------------- demo clock


class AdvanceIn(BaseModel):
    seconds: int = Field(ge=1, le=7 * 24 * 3600)


@router.post("/dev/clock/advance")
def advance_clock(body: AdvanceIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    now = clock.advance(db, body.seconds)
    log(logger, logging.INFO, "demo clock advanced", seconds=body.seconds, user_id=user.id)
    # Run a scheduler pass immediately so the UI reflects the jump without
    # waiting for the background worker's next tick.
    scheduling.scheduler_tick(db)
    return {"ok": True, "now_utc": now.isoformat() + "Z"}


@router.get("/dev/clock")
def get_clock(db: Session = Depends(get_db)):
    return {
        "now_utc": clock.now(db).isoformat() + "Z",
        "offset_seconds": clock.get_offset_seconds(db),
    }


@router.post("/dev/clock/reset")
def reset_clock(user: User = Depends(current_user), db: Session = Depends(get_db)):
    clock.reset(db)
    return {"ok": True}


@router.post("/dev/tick")
def manual_tick(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"dispositions": scheduling.scheduler_tick(db)}

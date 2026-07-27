"""Runtime call orchestration: answer, converse, execute tools, finalize.

Every tool the agent can invoke is validated server-side here — the LLM
(or local policy) can only *request* an action; this module checks
ownership, state, limits, and consent before anything changes.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import clock
from ..config import get_settings
from ..models import (
    CallRun,
    CallRunStatus,
    CallTurn,
    Commitment,
    CommitmentStatus,
    Goal,
    MotivationStyle,
    OccurrenceStatus,
    Reminder,
    ReminderOccurrence,
    ReminderStatus,
    User,
    UserPreferences,
    VoiceProfile,
    VoiceProfileStatus,
)
from ..observability import log, metrics
from ..providers import get_llm_provider, get_voice_provider
from . import reminders as reminder_svc
from .states import audit, transition_call_run, transition_occurrence, transition_reminder

logger = logging.getLogger("echoself.calls")

TOOL_NAMES = {
    "getReminderContext", "markReminderComplete", "snoozeReminder", "rescheduleReminder",
    "skipCurrentOccurrence", "cancelReminder", "scheduleFollowUpCall", "updateMotivationStyle",
    "recordUserCommitment", "endCall",
}


class CallStateError(Exception):
    pass


def _entities(session: Session, run: CallRun) -> tuple[ReminderOccurrence, Reminder, User]:
    occ = session.get(ReminderOccurrence, run.occurrence_id)
    reminder = session.get(Reminder, occ.reminder_id)
    user = session.get(User, reminder.user_id)
    return occ, reminder, user


def build_context(session: Session, run: CallRun) -> dict[str, Any]:
    occ, reminder, user = _entities(session, run)
    goal = session.get(Goal, reminder.goal_id) if reminder.goal_id else None
    now = clock.now(session)
    commitments = session.execute(
        select(Commitment).where(Commitment.occurrence_id == occ.id)
    ).scalars().all()
    # Only accountability-relevant context is exposed to the agent (privacy rule).
    return {
        "user_name": user.name or "there",
        "timezone": user.timezone,
        "now_utc": now,
        "current_local_time": reminder_svc.fmt_local(now, reminder.timezone),
        "reminder_title": reminder.title,
        "reminder_action": reminder.action or reminder.title,
        "event_phrase": "at " + reminder_svc.fmt_local(reminder.event_time, reminder.timezone),
        "goal_reason": goal.reason if goal else "",
        "motivation_style": reminder.motivation_style,
        "attempt_count": run.attempt_number,
        "follow_up_minutes": reminder.follow_up_minutes,
        "previous_commitments": "; ".join(c.statement for c in commitments) or "",
    }


def _transcript(session: Session, run: CallRun) -> list[dict[str, str]]:
    turns = session.execute(
        select(CallTurn).where(CallTurn.call_run_id == run.id).order_by(CallTurn.seq)
    ).scalars().all()
    return [{"speaker": t.speaker, "text": t.text} for t in turns]


def _add_turn(
    session: Session, run: CallRun, speaker: str, text: str,
    *, tool_calls: list[dict] | None = None, latency_ms: int = 0,
) -> CallTurn:
    seq = len(session.execute(select(CallTurn.id).where(CallTurn.call_run_id == run.id)).all())
    turn = CallTurn(
        call_run_id=run.id,
        seq=seq,
        speaker=speaker,
        text=text,
        tool_call=json.dumps(tool_calls) if tool_calls else None,
        latency_ms=latency_ms,
        timestamp=clock.now(session),
    )
    session.add(turn)
    session.flush()
    return turn


def _voice_id(session: Session, user: User) -> str | None:
    profile = session.execute(
        select(VoiceProfile).where(
            VoiceProfile.user_id == user.id,
            VoiceProfile.status == VoiceProfileStatus.READY,
            VoiceProfile.deleted_at.is_(None),
        )
    ).scalars().first()
    return profile.provider_voice_id if profile else None  # None -> fallback voice


def answer_call(session: Session, run: CallRun) -> dict[str, Any]:
    """Call was answered (sim button or Twilio webhook). Produces the opening
    assistant turn, including the mandatory AI disclosure."""
    if run.status not in (CallRunStatus.DIALING, CallRunStatus.RINGING):
        raise CallStateError(f"call is {run.status}, cannot answer")
    now = clock.now(session)
    run.answered_at = now
    transition_call_run(session, run, CallRunStatus.ANSWERED, reason="answered")
    metrics.incr("calls.answered")

    occ, reminder, user = _entities(session, run)
    context = build_context(session, run)
    turn = get_llm_provider().conversation_turn(context=context, transcript=[], user_text=None)
    synthesis = get_voice_provider().synthesize(voice_id=_voice_id(session, user), text=turn.say)
    _add_turn(session, run, "assistant", turn.say)
    transition_call_run(session, run, CallRunStatus.CONVERSING, reason="greeted")
    audit(session, "call.answered", user_id=user.id, entity_type="CallRun", entity_id=run.id)
    return {"say": turn.say, "audio_path": synthesis.audio_path, "voice_id": synthesis.voice_id,
            "call_over": False}


def user_turn(session: Session, run: CallRun, text: str) -> dict[str, Any]:
    """One user utterance -> agent decision -> validated tool execution ->
    assistant reply. Returns what to speak plus whether the call ended."""
    if run.status != CallRunStatus.CONVERSING:
        raise CallStateError(f"call is {run.status}, cannot converse")
    started = datetime.now()
    now = clock.now(session)
    settings = get_settings()
    occ, reminder, user = _entities(session, run)

    _add_turn(session, run, "user", text)

    # Max-duration guard.
    if run.answered_at and (now - run.answered_at).total_seconds() > settings.max_call_seconds:
        say = "We're at my time limit for this call — the reminder stays as it is. Bye for now."
        _add_turn(session, run, "assistant", say)
        finalize_call(session, run, outcome="TIMEOUT", reason="max_call_duration")
        return {"say": say, "call_over": True, "outcome": "TIMEOUT"}

    context = build_context(session, run)
    agent = get_llm_provider().conversation_turn(
        context=context, transcript=_transcript(session, run), user_text=text
    )

    executed: list[dict[str, Any]] = []
    tool_says: list[str] = []
    any_failed = False
    ended_via_tool = False
    for call in agent.tool_calls:
        name, args = call.get("name", ""), call.get("args", {}) or {}
        result = execute_tool(session, run, name, args)
        executed.append({"name": name, "args": args, "result": result})
        if result.get("say"):
            tool_says.append(result["say"])
        if not result.get("ok"):
            any_failed = True
        if result.get("ended"):
            ended_via_tool = True

    say = " ".join(filter(None, [agent.say, *tool_says])).strip() or "Okay."
    latency_ms = int((datetime.now() - started).total_seconds() * 1000)
    _add_turn(session, run, "assistant", say, tool_calls=executed, latency_ms=latency_ms)
    metrics.incr("conversation.turns")

    call_over = ended_via_tool
    if agent.should_end_call and not any_failed and not ended_via_tool:
        outcome = run.outcome or "NO_DECISION"
        finalize_call(session, run, outcome=outcome, reason="agent_end")
        call_over = True

    synthesis = get_voice_provider().synthesize(voice_id=_voice_id(session, user), text=say)
    return {
        "say": say,
        "audio_path": synthesis.audio_path,
        "call_over": call_over,
        "outcome": run.outcome,
        "tools": [{"name": e["name"], "ok": e["result"].get("ok")} for e in executed],
    }


# ---------------------------------------------------------------- tools


def execute_tool(session: Session, run: CallRun, name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Server-side validation and execution of an agent tool request."""
    if name not in TOOL_NAMES:
        return {"ok": False, "say": "", "error": f"unknown tool {name}"}
    occ, reminder, user = _entities(session, run)
    settings = get_settings()
    now = clock.now(session)
    result: dict[str, Any]

    try:
        if name == "getReminderContext":
            goal = session.get(Goal, reminder.goal_id) if reminder.goal_id else None
            reason = (goal.reason if goal else "") or reminder.description
            say = (f"You set this because: {reason}." if reason
                   else "You didn't record a reason — you just decided it mattered.")
            result = {"ok": True, "say": say}

        elif name == "markReminderComplete":
            if occ.status not in (OccurrenceStatus.IN_PROGRESS, OccurrenceStatus.PENDING):
                result = {"ok": False, "say": "This reminder is already settled."}
            else:
                reminder_svc.cancel_outstanding_runs(session, occ.id, reason="completed_on_call")
                transition_occurrence(session, occ, OccurrenceStatus.COMPLETED, reason="on_call")
                if reminder.status in (ReminderStatus.IN_PROGRESS, ReminderStatus.SNOOZED,
                                       ReminderStatus.SCHEDULED):
                    transition_reminder(session, reminder, ReminderStatus.COMPLETED, reason="on_call")
                for c in session.execute(
                    select(Commitment).where(Commitment.occurrence_id == occ.id,
                                             Commitment.status == CommitmentStatus.OPEN)
                ).scalars():
                    c.status = CommitmentStatus.KEPT
                if reminder.recurrence_rule:
                    reminder_svc.roll_to_next_occurrence(session, reminder)
                run.outcome = "COMPLETED"
                metrics.incr("reminders.completed")
                result = {"ok": True, "say": "Marked complete."}

        elif name in ("snoozeReminder", "scheduleFollowUpCall"):
            minutes = int(args.get("minutes", reminder.follow_up_minutes))
            if minutes <= 0 or minutes > 24 * 60:
                result = {"ok": False, "say": "I can only snooze between one minute and a day."}
            else:
                new_run, say = reminder_svc.snooze_reminder(
                    session, reminder,
                    minutes=minutes,
                    min_gap_minutes=settings.min_minutes_between_calls,
                    max_calls_per_occurrence=settings.max_calls_per_occurrence,
                    reason="user_requested_follow_up",
                )
                if new_run is not None:
                    run.outcome = "SNOOZED"
                    metrics.incr("calls.follow_up_scheduled")
                result = {"ok": new_run is not None, "say": say}

        elif name == "rescheduleReminder":
            raw = args.get("newEventTime", "")
            try:
                new_local = datetime.fromisoformat(raw)
            except (TypeError, ValueError):
                return {"ok": False, "say": "I couldn't pin down that date and time — say it again?"}
            if new_local.tzinfo is None:
                return {"ok": False, "say": "I need a full date and time to move this."}
            new_utc = reminder_svc.to_utc_naive(new_local)
            if new_utc <= now:
                result = {"ok": False, "say": "That time is in the past — give me a future time."}
            else:
                reminder_svc.reschedule_reminder(session, reminder, new_event_utc=new_utc,
                                                 reason="rescheduled_on_call")
                run.outcome = "RESCHEDULED"
                result = {"ok": True, "say": (
                    f"Moved. New time: {reminder_svc.fmt_local(new_utc, reminder.timezone)}. "
                    f"I'll call at {reminder_svc.fmt_local(reminder.first_call_time, reminder.timezone)}."
                )}

        elif name == "skipCurrentOccurrence":
            reminder_svc.skip_occurrence(session, reminder, reason="skipped_on_call")
            run.outcome = "SKIPPED"
            nxt = "See you next time." if reminder.recurrence_rule else ""
            result = {"ok": True, "say": f"Skipped. {nxt}".strip()}

        elif name == "cancelReminder":
            opt_out_all = bool(args.get("optOutAll"))
            reminder_svc.cancel_reminder(session, reminder, reason=str(args.get("reason", "on_call")))
            if opt_out_all:
                user.opted_out_all_calls = True
                audit(session, "user.opted_out_all_calls", user_id=user.id)
                run.outcome = "OPTED_OUT"
                say = "Done — no more calls from EchoSelf unless you turn them back on in the app."
            else:
                run.outcome = "CANCELED"
                say = "Canceled — you won't hear about this one again."
            metrics.incr("reminders.canceled")
            result = {"ok": True, "say": say}

        elif name == "updateMotivationStyle":
            style = str(args.get("style", "")).upper()
            if style not in MotivationStyle.__members__:
                result = {"ok": False, "say": "I can be gentle, direct, or relentless — which one?"}
            else:
                reminder.motivation_style = style
                prefs = session.get(UserPreferences, user.id)
                if prefs:
                    prefs.motivation_style = style
                audit(session, "preferences.motivation_style", user_id=user.id, style=style)
                result = {"ok": True, "say": f"I'll be more {style.lower()} from now on."}

        elif name == "recordUserCommitment":
            statement = str(args.get("statement", "")).strip()[:500]
            if not statement:
                result = {"ok": False, "say": ""}
            else:
                session.add(Commitment(
                    occurrence_id=occ.id, call_run_id=run.id, statement=statement,
                    committed_for=now,
                ))
                session.flush()
                result = {"ok": True, "say": ""}

        elif name == "endCall":
            outcome = str(args.get("outcome", run.outcome or "NO_DECISION"))
            finalize_call(session, run, outcome=outcome, reason="tool_end")
            result = {"ok": True, "say": "", "ended": True}

        else:  # pragma: no cover
            result = {"ok": False, "say": "", "error": "unhandled"}
    except Exception as exc:
        log(logger, logging.ERROR, "tool execution error", tool=name, call_run_id=run.id,
            error=str(exc))
        return {"ok": False, "say": "Something went wrong on my side doing that.", "error": str(exc)}

    audit(session, "call.tool_executed", user_id=user.id, entity_type="CallRun",
          entity_id=run.id, tool=name, ok=result.get("ok"))
    metrics.incr(f"tools.{name}")
    return result


# ---------------------------------------------------------------- finalize


def finalize_call(session: Session, run: CallRun, *, outcome: str, reason: str) -> None:
    if run.status in (CallRunStatus.COMPLETED, CallRunStatus.FAILED, CallRunStatus.CANCELED):
        return
    now = clock.now(session)
    settings = get_settings()
    run.ended_at = now
    run.outcome = outcome
    transcript = _transcript(session, run)
    run.summary = get_llm_provider().summarize_call(transcript=transcript, outcome=outcome)
    if run.answered_at:
        minutes = max(1, int((now - run.answered_at).total_seconds() // 60) + 1)
        run.estimated_cost_cents = minutes * settings.estimated_cost_cents_per_call_minute
    transition_call_run(session, run, CallRunStatus.COMPLETED, reason=reason)

    occ, reminder, user = _entities(session, run)
    # Undecided outcomes: schedule a policy follow-up if allowed, else expire.
    if outcome in ("NO_DECISION", "TIMEOUT") and occ.status in (
        OccurrenceStatus.IN_PROGRESS, OccurrenceStatus.PENDING
    ):
        new_run, _say = reminder_svc.snooze_reminder(
            session, reminder,
            minutes=reminder.follow_up_minutes,
            min_gap_minutes=settings.min_minutes_between_calls,
            max_calls_per_occurrence=settings.max_calls_per_occurrence,
            reason="undecided_follow_up",
        ) if reminder.motivation_style in ("DIRECT", "RELENTLESS") else (None, "")
        if new_run is None:
            if occ.status == OccurrenceStatus.IN_PROGRESS:
                transition_occurrence(session, occ, OccurrenceStatus.EXPIRED, reason="undecided")
            if reminder.status in (ReminderStatus.IN_PROGRESS, ReminderStatus.SNOOZED,
                                   ReminderStatus.SCHEDULED):
                transition_reminder(session, reminder, ReminderStatus.EXPIRED, reason="undecided")
            if reminder.recurrence_rule:
                reminder_svc.roll_to_next_occurrence(session, reminder)
    audit(session, "call.finalized", user_id=user.id, entity_type="CallRun",
          entity_id=run.id, outcome=outcome, reason=reason)
    log(logger, logging.INFO, "call finalized", call_run_id=run.id, outcome=outcome,
        reminder_id=reminder.id, cost_cents=run.estimated_cost_cents)

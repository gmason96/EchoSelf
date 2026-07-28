"""Validated state machines for reminders, occurrences, and call runs.

Every transition goes through ``transition_*``, which validates the move
against the table below and writes an AuditEvent, giving an auditable
history of all state changes.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy.orm import Session

from ..models import (
    AuditEvent,
    CallRun,
    CallRunStatus,
    OccurrenceStatus,
    Reminder,
    ReminderOccurrence,
    ReminderStatus,
)
from ..observability import log, metrics

logger = logging.getLogger("echoself.states")


class InvalidTransition(Exception):
    def __init__(self, entity: str, current: str, target: str):
        super().__init__(f"invalid {entity} transition {current} -> {target}")
        self.entity, self.current, self.target = entity, current, target


REMINDER_TRANSITIONS: dict[str, set[str]] = {
    ReminderStatus.DRAFT: {ReminderStatus.SCHEDULED, ReminderStatus.CANCELED},
    ReminderStatus.SCHEDULED: {
        ReminderStatus.IN_PROGRESS,
        ReminderStatus.SNOOZED,
        ReminderStatus.COMPLETED,
        ReminderStatus.SKIPPED,
        ReminderStatus.CANCELED,
        ReminderStatus.EXPIRED,
        ReminderStatus.FAILED,
    },
    ReminderStatus.IN_PROGRESS: {
        ReminderStatus.COMPLETED,
        ReminderStatus.SNOOZED,
        ReminderStatus.SKIPPED,
        ReminderStatus.CANCELED,
        ReminderStatus.FAILED,
        ReminderStatus.SCHEDULED,  # recurring: next occurrence scheduled
        ReminderStatus.EXPIRED,
    },
    ReminderStatus.SNOOZED: {
        ReminderStatus.IN_PROGRESS,
        ReminderStatus.SCHEDULED,
        ReminderStatus.COMPLETED,
        ReminderStatus.SKIPPED,
        ReminderStatus.CANCELED,
        ReminderStatus.FAILED,
        ReminderStatus.EXPIRED,
    },
    ReminderStatus.COMPLETED: {ReminderStatus.SCHEDULED},  # recurring rollover
    ReminderStatus.SKIPPED: {ReminderStatus.SCHEDULED},  # recurring rollover
    ReminderStatus.FAILED: {ReminderStatus.SCHEDULED},
    ReminderStatus.CANCELED: set(),
    ReminderStatus.EXPIRED: {ReminderStatus.SCHEDULED},
}

OCCURRENCE_TRANSITIONS: dict[str, set[str]] = {
    OccurrenceStatus.PENDING: {
        OccurrenceStatus.IN_PROGRESS,
        OccurrenceStatus.COMPLETED,
        OccurrenceStatus.SKIPPED,
        OccurrenceStatus.CANCELED,
        OccurrenceStatus.EXPIRED,
        OccurrenceStatus.FAILED,
    },
    OccurrenceStatus.IN_PROGRESS: {
        OccurrenceStatus.COMPLETED,
        OccurrenceStatus.SKIPPED,
        OccurrenceStatus.CANCELED,
        OccurrenceStatus.EXPIRED,
        OccurrenceStatus.FAILED,
        OccurrenceStatus.PENDING,  # snooze re-arms the occurrence
    },
    OccurrenceStatus.COMPLETED: set(),
    OccurrenceStatus.SKIPPED: set(),
    OccurrenceStatus.CANCELED: set(),
    OccurrenceStatus.EXPIRED: set(),
    OccurrenceStatus.FAILED: set(),
}

CALL_RUN_TRANSITIONS: dict[str, set[str]] = {
    CallRunStatus.QUEUED: {CallRunStatus.LEASED, CallRunStatus.CANCELED},
    CallRunStatus.LEASED: {
        CallRunStatus.DIALING,
        CallRunStatus.QUEUED,  # lease released / expired
        CallRunStatus.CANCELED,
        CallRunStatus.FAILED,
    },
    CallRunStatus.DIALING: {
        CallRunStatus.RINGING,
        CallRunStatus.ANSWERED,
        CallRunStatus.BUSY,
        CallRunStatus.NO_ANSWER,
        CallRunStatus.FAILED,
        CallRunStatus.CANCELED,
    },
    CallRunStatus.RINGING: {
        CallRunStatus.ANSWERED,
        CallRunStatus.BUSY,
        CallRunStatus.NO_ANSWER,
        CallRunStatus.FAILED,
        CallRunStatus.CANCELED,
    },
    CallRunStatus.ANSWERED: {
        CallRunStatus.CONVERSING,
        CallRunStatus.COMPLETED,
        CallRunStatus.FAILED,
    },
    CallRunStatus.CONVERSING: {CallRunStatus.COMPLETED, CallRunStatus.FAILED},
    CallRunStatus.COMPLETED: set(),
    CallRunStatus.NO_ANSWER: set(),
    CallRunStatus.BUSY: set(),
    CallRunStatus.FAILED: set(),
    CallRunStatus.CANCELED: set(),
}


def audit(
    session: Session,
    event_type: str,
    *,
    user_id: str | None = None,
    entity_type: str = "",
    entity_id: str = "",
    **metadata: Any,
) -> None:
    session.add(
        AuditEvent(
            user_id=user_id,
            event_type=event_type,
            entity_type=entity_type,
            entity_id=entity_id,
            metadata_json=json.dumps(metadata, default=str),
        )
    )


def _check(entity: str, table: dict[str, set[str]], current: str, target: str) -> None:
    if target not in table.get(current, set()):
        raise InvalidTransition(entity, current, target)


def transition_reminder(
    session: Session, reminder: Reminder, target: ReminderStatus, *, reason: str = ""
) -> None:
    _check("reminder", REMINDER_TRANSITIONS, reminder.status, target)
    previous = reminder.status
    reminder.status = target
    reminder.version += 1
    audit(
        session,
        "reminder.transition",
        user_id=reminder.user_id,
        entity_type="Reminder",
        entity_id=reminder.id,
        from_status=previous,
        to_status=str(target),
        reason=reason,
    )
    log(logger, logging.INFO, "reminder transition", reminder_id=reminder.id,
        from_status=previous, to_status=str(target), reason=reason)


def transition_occurrence(
    session: Session, occurrence: ReminderOccurrence, target: OccurrenceStatus, *, reason: str = ""
) -> None:
    _check("occurrence", OCCURRENCE_TRANSITIONS, occurrence.status, target)
    previous = occurrence.status
    occurrence.status = target
    audit(
        session,
        "occurrence.transition",
        entity_type="ReminderOccurrence",
        entity_id=occurrence.id,
        from_status=previous,
        to_status=str(target),
        reason=reason,
    )


def transition_call_run(
    session: Session, run: CallRun, target: CallRunStatus, *, reason: str = ""
) -> None:
    _check("call_run", CALL_RUN_TRANSITIONS, run.status, target)
    previous = run.status
    run.status = target
    metrics.incr(f"call_run.{str(target).lower()}")
    audit(
        session,
        "call_run.transition",
        entity_type="CallRun",
        entity_id=run.id,
        from_status=previous,
        to_status=str(target),
        reason=reason,
        provider_call_id=run.provider_call_id,
        attempt=run.attempt_number,
    )
    log(logger, logging.INFO, "call_run transition", call_run_id=run.id,
        from_status=previous, to_status=str(target), reason=reason,
        provider_call_id=run.provider_call_id)

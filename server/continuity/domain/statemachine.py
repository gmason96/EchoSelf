"""The interview state machine — single source of truth.

Mirrored read-only into packages/core/src/statemachine.ts; the mirror is
drift-checked in CI (scripts/check_sm_mirror.py). Transitions not listed here
raise IllegalTransition; guards run before any write.
"""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

# States
CREATED = "created"
HANDOFF_SENT = "handoff_sent"
HANDOFF_CONFIRMED = "handoff_confirmed"
SCHEDULED = "scheduled"
REMINDED = "reminded"
IN_PROGRESS = "in_progress"
COMPLETED = "completed"
MISSED = "missed"
ABORTED_NO_CONSENT = "aborted_no_consent"
DROPPED_MIDCALL = "dropped_midcall"
REBOOKING = "rebooking"
CANCELED = "canceled"

ALL_STATES: frozenset[str] = frozenset({
    CREATED, HANDOFF_SENT, HANDOFF_CONFIRMED, SCHEDULED, REMINDED, IN_PROGRESS,
    COMPLETED, MISSED, ABORTED_NO_CONSENT, DROPPED_MIDCALL, REBOOKING, CANCELED,
})

TERMINAL: frozenset[str] = frozenset({COMPLETED, CANCELED})

ALLOWED: dict[str, frozenset[str]] = {
    CREATED: frozenset({HANDOFF_SENT, CANCELED}),
    HANDOFF_SENT: frozenset({HANDOFF_CONFIRMED, CANCELED}),
    HANDOFF_CONFIRMED: frozenset({SCHEDULED, CANCELED}),
    SCHEDULED: frozenset({REMINDED, IN_PROGRESS, MISSED, CANCELED}),
    REMINDED: frozenset({IN_PROGRESS, MISSED, CANCELED}),
    IN_PROGRESS: frozenset({COMPLETED, ABORTED_NO_CONSENT, DROPPED_MIDCALL}),
    MISSED: frozenset({REBOOKING, CANCELED}),
    ABORTED_NO_CONSENT: frozenset({REBOOKING, CANCELED}),
    DROPPED_MIDCALL: frozenset({REBOOKING, COMPLETED}),
    REBOOKING: frozenset({SCHEDULED, CANCELED}),
    COMPLETED: frozenset(),
    CANCELED: frozenset(),
}


class IllegalTransition(Exception):  # noqa: N818 — domain term of art
    def __init__(self, from_state: str, to_state: str, why: str = "") -> None:
        self.from_state, self.to_state, self.why = from_state, to_state, why
        super().__init__(f"illegal transition {from_state} -> {to_state}: {why or 'not allowed'}")


def can_transition(from_state: str, to_state: str) -> bool:
    return to_state in ALLOWED.get(from_state, frozenset())


def check_transition(
    from_state: str,
    to_state: str,
    *,
    scheduled_for: datetime | None = None,
    tz: str | None = None,
    has_active_call: bool = False,
    consent_granted: bool = False,
    audio_persisted: bool = False,
    now: datetime | None = None,
) -> None:
    """Raise IllegalTransition unless the move and its guards hold."""
    if from_state not in ALL_STATES or to_state not in ALL_STATES:
        raise IllegalTransition(from_state, to_state, "unknown state")
    if not can_transition(from_state, to_state):
        raise IllegalTransition(from_state, to_state)
    now = now or datetime.now(UTC)

    if to_state == SCHEDULED:
        if scheduled_for is None or scheduled_for.tzinfo is None:
            raise IllegalTransition(from_state, to_state, "scheduled_for must be tz-aware")
        if scheduled_for <= now:
            raise IllegalTransition(from_state, to_state, "scheduled_for must be in the future")
        if not tz:
            raise IllegalTransition(from_state, to_state, "IANA timezone required")
        try:
            ZoneInfo(tz)
        except Exception as exc:
            raise IllegalTransition(from_state, to_state, f"invalid timezone {tz!r}") from exc

    if to_state == IN_PROGRESS and not has_active_call:
        raise IllegalTransition(from_state, to_state, "no active call")

    if to_state == COMPLETED and audio_persisted and not consent_granted:
        # Belt (service layer) — braces are the DB trigger and the recording
        # store's consent gate. Audio without consent must be unreachable.
        raise IllegalTransition(from_state, to_state, "audio persisted without consent")

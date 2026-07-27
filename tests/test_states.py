"""Unit tests: state machine validation and quiet hours."""

from datetime import datetime

import pytest

from echoself.domain.scheduling import in_quiet_hours
from echoself.domain.states import (
    CALL_RUN_TRANSITIONS,
    OCCURRENCE_TRANSITIONS,
    REMINDER_TRANSITIONS,
    InvalidTransition,
    _check,
)
from echoself.models import CallRunStatus, ReminderStatus, UserPreferences


def test_valid_reminder_transitions():
    _check("reminder", REMINDER_TRANSITIONS, ReminderStatus.SCHEDULED, ReminderStatus.IN_PROGRESS)
    _check("reminder", REMINDER_TRANSITIONS, ReminderStatus.IN_PROGRESS, ReminderStatus.COMPLETED)
    _check("reminder", REMINDER_TRANSITIONS, ReminderStatus.SNOOZED, ReminderStatus.IN_PROGRESS)


def test_invalid_reminder_transitions_raise():
    with pytest.raises(InvalidTransition):
        _check("reminder", REMINDER_TRANSITIONS, ReminderStatus.CANCELED, ReminderStatus.SCHEDULED)
    with pytest.raises(InvalidTransition):
        _check("reminder", REMINDER_TRANSITIONS, ReminderStatus.COMPLETED, ReminderStatus.IN_PROGRESS)


def test_call_run_transitions():
    _check("call_run", CALL_RUN_TRANSITIONS, CallRunStatus.QUEUED, CallRunStatus.LEASED)
    _check("call_run", CALL_RUN_TRANSITIONS, CallRunStatus.RINGING, CallRunStatus.NO_ANSWER)
    with pytest.raises(InvalidTransition):
        _check("call_run", CALL_RUN_TRANSITIONS, CallRunStatus.COMPLETED, CallRunStatus.QUEUED)
    with pytest.raises(InvalidTransition):
        _check("call_run", CALL_RUN_TRANSITIONS, CallRunStatus.QUEUED, CallRunStatus.DIALING)


def test_every_declared_state_has_a_row():
    assert set(REMINDER_TRANSITIONS) == set(ReminderStatus)
    assert set(CALL_RUN_TRANSITIONS) == set(CallRunStatus)
    assert len(OCCURRENCE_TRANSITIONS) == 7


def _prefs(start, end):
    p = UserPreferences(user_id="u")
    p.quiet_hours_start, p.quiet_hours_end = start, end
    return p


def test_quiet_hours_same_day_window():
    p = _prefs("13:00", "14:00")
    assert in_quiet_hours(p, datetime(2026, 7, 27, 13, 30))
    assert not in_quiet_hours(p, datetime(2026, 7, 27, 14, 0))


def test_quiet_hours_crossing_midnight():
    p = _prefs("22:00", "07:30")
    assert in_quiet_hours(p, datetime(2026, 7, 27, 23, 15))
    assert in_quiet_hours(p, datetime(2026, 7, 27, 6, 0))
    assert not in_quiet_hours(p, datetime(2026, 7, 27, 12, 0))


def test_no_quiet_hours_configured():
    assert not in_quiet_hours(_prefs(None, None), datetime(2026, 7, 27, 3, 0))
    assert not in_quiet_hours(None, datetime(2026, 7, 27, 3, 0))

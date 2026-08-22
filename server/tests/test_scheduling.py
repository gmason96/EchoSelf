"""M4: the completion machinery. State machine corners, timezone truth,
reminder ladder behind its default-OFF flag."""

import os
from datetime import UTC, datetime, timedelta

import pytest
from zoneinfo import ZoneInfo

from continuity.domain import statemachine as sm
from continuity.providers import registry
from continuity.services.scheduling import SchedulingError, local_wall_to_utc
from tests.conftest import buy_and_intake

pytestmark = pytest.mark.scheduling


# ── unit: the machine itself ────────────────────────────────────────────

def test_every_illegal_transition_raises():
    for frm in sm.ALL_STATES:
        for to in sm.ALL_STATES:
            if to in sm.ALLOWED[frm]:
                continue
            with pytest.raises(sm.IllegalTransition):
                sm.check_transition(frm, to)


def test_terminal_states_have_no_exits():
    assert sm.ALLOWED[sm.COMPLETED] == frozenset()
    assert sm.ALLOWED[sm.CANCELED] == frozenset()


def test_schedule_guard_requires_future_aware_time():
    past = datetime.now(UTC) - timedelta(hours=1)
    with pytest.raises(sm.IllegalTransition, match="future"):
        sm.check_transition(sm.HANDOFF_CONFIRMED, sm.SCHEDULED,
                            scheduled_for=past, tz="America/Chicago")
    naive = datetime.now() + timedelta(days=1)  # noqa: DTZ005
    with pytest.raises(sm.IllegalTransition, match="tz-aware"):
        sm.check_transition(sm.HANDOFF_CONFIRMED, sm.SCHEDULED,
                            scheduled_for=naive.replace(tzinfo=None),
                            tz="America/Chicago")
    future = datetime.now(UTC) + timedelta(days=1)
    with pytest.raises(sm.IllegalTransition, match="timezone"):
        sm.check_transition(sm.HANDOFF_CONFIRMED, sm.SCHEDULED,
                            scheduled_for=future, tz="Mars/Olympus")


def test_in_progress_requires_active_call():
    with pytest.raises(sm.IllegalTransition, match="no active call"):
        sm.check_transition(sm.SCHEDULED, sm.IN_PROGRESS, has_active_call=False)


# ── unit: timezone truth ────────────────────────────────────────────────

def test_wall_time_conversion_is_parent_local():
    utc = local_wall_to_utc("2026-12-08", "10:00", "America/Los_Angeles")
    assert utc.hour == 18  # PST is UTC-8 in December
    back = utc.astimezone(ZoneInfo("America/Los_Angeles"))
    assert (back.hour, back.minute) == (10, 0)


def test_dst_spring_forward_gap_is_refused():
    # 2027-03-14 02:30 does not exist in US Eastern (clocks jump 2→3am).
    with pytest.raises(SchedulingError, match="doesn't exist"):
        local_wall_to_utc("2027-03-14", "02:30", "America/New_York")


def test_dst_fall_back_ambiguity_takes_first_pass():
    # 2026-11-01 01:30 US Eastern happens twice; we take the first (EDT).
    utc = local_wall_to_utc("2026-11-01", "01:30", "America/New_York")
    assert utc.hour == 5  # EDT = UTC-4 → 05:30Z, not 06:30Z


# ── API: the golden scheduling path ─────────────────────────────────────

def _first_interview_id(client):
    return next(i["id"] for i in client.get("/api/family/overview").json()["interviews"]
                if i["n"] == 1)


def _future(days=3, hour=10):
    d = datetime.now(UTC) + timedelta(days=days)
    return d.strftime("%Y-%m-%d"), f"{hour:02d}:00"


def test_handoff_then_schedule_flow(client, fake_payments):
    buy_and_intake(client, fake_payments)  # storyteller tz America/Chicago
    draft = client.get("/api/family/handoff").json()
    assert "Dorothy" in draft["sms"] and "person" in draft["sms"]
    assert "how she and dad met" in draft["sms"].lower()
    assert "Do the first one for me" in draft["coaching"]

    iid = _first_interview_id(client)
    assert client.post(f"/api/family/interviews/{iid}/handoff-sent"
                       ).json()["state"] == "handoff_sent"
    assert client.post(f"/api/family/interviews/{iid}/handoff-confirmed"
                       ).json()["state"] == "handoff_confirmed"
    date, time = _future()
    r = client.post(f"/api/family/interviews/{iid}/schedule",
                    json={"date": date, "time": time})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["state"] == "scheduled" and body["timezone"] == "America/Chicago"
    # Stored instant is the parent's 10:00 wall clock, not the buyer's.
    stored = datetime.fromisoformat(body["scheduled_for"])
    local = stored.astimezone(ZoneInfo("America/Chicago"))
    assert (local.hour, local.minute) == (10, 0)


def test_cannot_schedule_before_handoff(client, fake_payments):
    buy_and_intake(client, fake_payments)
    iid = _first_interview_id(client)
    date, time = _future()
    r = client.post(f"/api/family/interviews/{iid}/schedule",
                    json={"date": date, "time": time})
    assert r.status_code == 409  # created → scheduled is not a legal move


def test_nonexistent_local_time_rejected_via_api(client, fake_payments):
    buy_and_intake(client, fake_payments, tz="America/New_York")
    iid = _first_interview_id(client)
    client.post(f"/api/family/interviews/{iid}/handoff-sent")
    client.post(f"/api/family/interviews/{iid}/handoff-confirmed")
    r = client.post(f"/api/family/interviews/{iid}/schedule",
                    json={"date": "2027-03-14", "time": "02:30"})
    assert r.status_code == 422 and "doesn't exist" in r.json()["detail"]


def _schedule_first(client, fake_payments, hours_out=23):
    buy_and_intake(client, fake_payments)
    iid = _first_interview_id(client)
    client.post(f"/api/family/interviews/{iid}/handoff-sent")
    client.post(f"/api/family/interviews/{iid}/handoff-confirmed")
    when = datetime.now(UTC) + timedelta(hours=hours_out)
    local = when.astimezone(ZoneInfo("America/Chicago"))
    r = client.post(f"/api/family/interviews/{iid}/schedule",
                    json={"date": local.strftime("%Y-%m-%d"),
                          "time": local.strftime("%H:%M")})
    assert r.status_code == 200, r.text
    return iid


def test_reminder_flag_off_suppresses_but_records(client, fake_payments, staff_client):
    iid = _schedule_first(client, fake_payments, hours_out=23)  # reminder already due
    before = len(registry.notify().sent)
    tick = staff_client.post("/api/admin/reminders/tick").json()
    assert tick == {"sent": 0, "suppressed": 1}
    assert len(registry.notify().sent) == before  # ZERO sends with flag off
    states = {i["n"]: i["state"]
              for i in client.get("/api/family/overview").json()["interviews"]}
    assert states[1] == "reminded"
    assert iid  # interview still addressable


def test_reminder_flag_on_sends_via_buyer_for_session_one(client, fake_payments,
                                                          staff_client):
    from continuity.config import settings
    os.environ["CONTINUITY_REMINDERS_ENABLED"] = "true"
    settings.cache_clear()
    try:
        _schedule_first(client, fake_payments, hours_out=23)
        tick = staff_client.post("/api/admin/reminders/tick").json()
        assert tick == {"sent": 1, "suppressed": 0}
        sent = registry.notify().sent[-1]
        assert sent.template == "buyer_relay_reminder"
        assert sent.channel == "email"          # session 1 nudges the BUYER,
        assert "Dorothy" in sent.subject        # never cold-texts the parent
    finally:
        os.environ.pop("CONTINUITY_REMINDERS_ENABLED")
        settings.cache_clear()


def test_missed_rebook_cycle(client, fake_payments, staff_client):
    iid = _schedule_first(client, fake_payments)
    for to_state, expect in (("missed", "missed"), ("rebooking", "rebooking")):
        r = staff_client.post("/api/admin/interviews/transition",
                              json={"interview_id": iid, "to_state": to_state,
                                    "reason": "no answer x2, buyer retriaging"})
        assert r.status_code == 200 and r.json()["state"] == expect
    date, time = _future(days=5)
    r = client.post(f"/api/family/interviews/{iid}/schedule",
                    json={"date": date, "time": time})
    assert r.status_code == 200 and r.json()["state"] == "scheduled"


def test_admin_cannot_force_illegal_jump(client, fake_payments, staff_client):
    buy_and_intake(client, fake_payments)
    iid = _first_interview_id(client)
    r = staff_client.post("/api/admin/interviews/transition",
                          json={"interview_id": iid, "to_state": "completed",
                                "reason": "trying to skip the machine"})
    assert r.status_code == 409


def test_transitions_are_audited(client, fake_payments):
    from sqlalchemy import select
    from continuity.db import system_session
    from continuity.models import InterviewTransition
    _schedule_first(client, fake_payments)
    with system_session() as db:
        rows = db.execute(select(InterviewTransition).order_by(
            InterviewTransition.id)).scalars().all()
        assert [(t.from_state, t.to_state) for t in rows] == [
            ("created", "handoff_sent"),
            ("handoff_sent", "handoff_confirmed"),
            ("handoff_confirmed", "scheduled")]

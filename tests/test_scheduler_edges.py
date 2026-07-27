"""Integration tests: scheduler idempotency, retries, races, limits, quiet hours."""

from datetime import datetime, timedelta

from conftest import advance, tick


def _mk_reminder(client, minutes_ahead=1, **overrides):
    now = datetime.fromisoformat(client.get("/v1/dev/clock").json()["now_utc"])
    event = now + timedelta(minutes=minutes_ahead)
    body = {
        "title": "Test task",
        "action": "do the thing",
        "event_time": event.isoformat().replace("+00:00", "Z")
        if event.tzinfo else event.isoformat() + "+00:00",
        "first_call_time": event.isoformat() + "+00:00" if not event.tzinfo else event.isoformat(),
        "follow_up_minutes": 10,
        "max_follow_ups": 1,
        **overrides,
    }
    r = client.post("/v1/reminders", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _ring(client, seconds=62):
    advance(client, seconds)
    incoming = client.get("/v1/sim/incoming").json()
    return incoming


def test_duplicate_ticks_do_not_duplicate_calls(user):
    client = user
    _mk_reminder(client)
    advance(client, 62)
    tick(client)
    tick(client)  # duplicate worker execution
    calls = client.get("/v1/calls").json()
    assert len(calls) == 1  # one physical dial only


def test_no_answer_retries_then_expires(user):
    client = user
    reminder = _mk_reminder(client)
    incoming = _ring(client)
    assert incoming["ringing"]
    # Let it ring out: reconciliation marks NO_ANSWER (45s ring timeout).
    advance(client, 60)
    calls = client.get("/v1/calls").json()
    assert any(c["status"] == "NO_ANSWER" for c in calls)
    # A retry was queued (max_follow_ups=1 -> 2 calls allowed).
    assert any(c["status"] in ("QUEUED", "RINGING") for c in calls)
    # Ring out the retry too (min gap is 5 minutes).
    advance(client, 5 * 60 + 10)
    assert client.get("/v1/sim/incoming").json()["ringing"]
    advance(client, 60)
    calls = client.get("/v1/calls").json()
    assert sum(1 for c in calls if c["status"] == "NO_ANSWER") == 2
    assert all(c["status"] != "QUEUED" for c in calls)  # limit reached, no more retries
    assert client.get(f"/v1/reminders/{reminder['id']}").json()["status"] == "EXPIRED"


def test_busy_decline(user):
    client = user
    _mk_reminder(client)
    incoming = _ring(client)
    call_id = incoming["active"]["call_id"]
    r = client.post(f"/v1/sim/calls/{call_id}/decline?busy=true")
    assert r.status_code == 200
    calls = client.get("/v1/calls").json()
    assert any(c["status"] == "BUSY" for c in calls)


def test_cancel_before_call_cancels_queued_run(user):
    client = user
    reminder = _mk_reminder(client, minutes_ahead=60)
    r = client.post(f"/v1/reminders/{reminder['id']}/cancel")
    assert r.status_code == 200
    advance(client, 3700)
    assert client.get("/v1/sim/incoming").json()["ringing"] is False
    calls = client.get("/v1/calls").json()
    assert all(c["status"] == "CANCELED" for c in calls)


def test_cancel_while_ringing_no_conversation(user):
    client = user
    reminder = _mk_reminder(client)
    incoming = _ring(client)
    assert incoming["ringing"]
    client.post(f"/v1/reminders/{reminder['id']}/cancel")
    call_id = incoming["active"]["call_id"]
    # Ring times out; canceled reminder must not trigger a retry call.
    advance(client, 60)
    calls = client.get("/v1/calls").json()
    assert all(c["status"] != "QUEUED" for c in calls), calls
    r = client.get(f"/v1/reminders/{reminder['id']}").json()
    assert r["status"] == "CANCELED"
    # Answering a dead call is rejected cleanly.
    resp = client.post(f"/v1/sim/calls/{call_id}/answer")
    assert resp.status_code in (200, 409)


def test_verbal_opt_out_stops_everything(user):
    client = user
    _mk_reminder(client)
    incoming = _ring(client)
    call_id = incoming["active"]["call_id"]
    client.post(f"/v1/sim/calls/{call_id}/answer")
    r = client.post(f"/v1/sim/calls/{call_id}/turn", json={"text": "Stop calling me."})
    body = r.json()
    assert body["outcome"] == "OPTED_OUT"
    assert client.get("/v1/auth/me").json()["opted_out_all_calls"] is True
    # New reminders will not dispatch while opted out.
    _mk_reminder(client)
    advance(client, 62)
    assert client.get("/v1/sim/incoming").json()["ringing"] is False


def test_quiet_hours_defer_call(user):
    client = user
    # Quiet hours: from 1 minute from now (local) for a wide window.
    now_utc = datetime.fromisoformat(client.get("/v1/dev/clock").json()["now_utc"])
    r = client.patch("/v1/preferences", json={"quiet_hours_start": "00:00",
                                              "quiet_hours_end": "23:59"})
    assert r.status_code == 200
    _mk_reminder(client)
    advance(client, 62)
    # Everything is quiet hours -> the run must be deferred, not ringing.
    assert client.get("/v1/sim/incoming").json()["ringing"] is False
    calls = client.get("/v1/calls").json()
    assert calls and calls[0]["status"] == "QUEUED"
    assert datetime.fromisoformat(calls[0]["scheduled_for"]) > now_utc.replace(tzinfo=None)


def test_follow_up_limit_enforced_in_conversation(user):
    client = user
    _mk_reminder(client, max_follow_ups=1)
    incoming = _ring(client)
    call_id = incoming["active"]["call_id"]
    client.post(f"/v1/sim/calls/{call_id}/answer")
    r = client.post(f"/v1/sim/calls/{call_id}/turn", json={"text": "call me again in ten minutes"})
    assert r.json()["outcome"] == "SNOOZED"
    # Follow-up call arrives; asking for yet another snooze exceeds the limit.
    advance(client, 600)
    incoming = client.get("/v1/sim/incoming").json()
    call2 = incoming["active"]["call_id"]
    client.post(f"/v1/sim/calls/{call2}/answer")
    r = client.post(f"/v1/sim/calls/{call2}/turn", json={"text": "call me again in ten minutes"})
    body = r.json()
    assert any(t["name"] == "scheduleFollowUpCall" and not t["ok"] for t in body["tools"])
    assert "limit" in body["say"].lower()
    assert body["call_over"] is False  # call stays open for a real decision
    r = client.post(f"/v1/sim/calls/{call2}/turn", json={"text": "fine, mark it complete"})
    assert r.json()["outcome"] == "COMPLETED"


def test_snooze_minimum_gap_clamped(user):
    client = user
    _mk_reminder(client)
    incoming = _ring(client)
    call_id = incoming["active"]["call_id"]
    client.post(f"/v1/sim/calls/{call_id}/answer")
    r = client.post(f"/v1/sim/calls/{call_id}/turn", json={"text": "give me two minutes"})
    body = r.json()
    assert body["outcome"] == "SNOOZED"
    assert "5 minutes" in body["say"]  # clamped to the 5-minute minimum gap


def test_reschedule_during_call(user):
    client = user
    reminder = _mk_reminder(client)
    incoming = _ring(client)
    call_id = incoming["active"]["call_id"]
    client.post(f"/v1/sim/calls/{call_id}/answer")
    r = client.post(f"/v1/sim/calls/{call_id}/turn",
                    json={"text": "Move it to tomorrow at 4 pm"})
    body = r.json()
    assert body["outcome"] == "RESCHEDULED", body
    assert "4:00 PM" in body["say"]
    updated = client.get(f"/v1/reminders/{reminder['id']}").json()
    assert updated["status"] == "SCHEDULED"


def test_recurring_reminder_rolls_next_occurrence(user):
    client = user
    now = datetime.fromisoformat(client.get("/v1/dev/clock").json()["now_utc"])
    event = now + timedelta(minutes=1)
    reminder = _mk_reminder(client, recurrence_rule="FREQ=DAILY")
    incoming = _ring(client)
    call_id = incoming["active"]["call_id"]
    client.post(f"/v1/sim/calls/{call_id}/answer")
    r = client.post(f"/v1/sim/calls/{call_id}/turn", json={"text": "skip today"})
    assert r.json()["outcome"] == "SKIPPED"
    # A next-day call is queued and the reminder is scheduled again.
    calls = client.get("/v1/calls").json()
    queued = [c for c in calls if c["status"] == "QUEUED"]
    assert len(queued) == 1
    nxt = datetime.fromisoformat(queued[0]["scheduled_for"])
    assert nxt > event.replace(tzinfo=None) + timedelta(hours=20)
    assert client.get(f"/v1/reminders/{reminder['id']}").json()["status"] == "SCHEDULED"

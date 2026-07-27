"""Unit tests: natural-language interpretation, timezones, DST, ambiguity."""

from datetime import datetime

from echoself.domain.interpret import interpret

TZ = "America/New_York"
NOW = datetime(2026, 7, 27, 16, 0)  # Monday, 12:00 EDT


def run(text, now=NOW, tz=TZ):
    return interpret(text, timezone=tz, now_utc=now)


def test_run_tomorrow_with_offset_and_follow_up():
    r = run("I want to run tomorrow at 3 p.m. Call me five minutes before, "
            "and if I'm not ready, call me again in ten minutes.")
    assert r.event_time.isoformat() == "2026-07-28T15:00:00-04:00"
    assert r.first_call_time.isoformat() == "2026-07-28T14:55:00-04:00"
    assert r.call_offset_minutes == 5
    assert r.follow_up_minutes == 10
    assert r.ambiguities == []
    assert "July 28, 2026 at 3:00 PM" in r.confirmation_text
    assert "2:55 PM" in r.confirmation_text


def test_call_time_and_event_time_distinguished():
    r = run("Call me tomorrow at 2:55 to get ready for my 3 p.m. run.")
    assert r.event_time.hour == 15
    assert r.first_call_time.hour == 14 and r.first_call_time.minute == 55
    assert r.call_offset_minutes == 5


def test_every_weekday_without_time_is_ambiguous():
    r = run("Every weekday, call me ten minutes before the gym.")
    assert r.recurrence_rule == "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR"
    assert any(a.field == "eventTime" for a in r.ambiguities)
    assert r.event_time is None  # never silently scheduled


def test_in_two_hours_relative():
    r = run("Call me in two hours and make sure I start studying.")
    assert r.event_time.isoformat() == "2026-07-27T14:00:00-04:00"
    assert r.ambiguities == []


def test_in_24_hours():
    r = run("In 24 hours remind me to check the oven")
    assert r.event_time.isoformat() == "2026-07-28T12:00:00-04:00"


def test_at_8_tonight():
    r = run("At 8 tonight, remind me to send the application.")
    assert r.event_time.isoformat() == "2026-07-27T20:00:00-04:00"
    assert r.action == "send the application"


def test_every_other_tuesday():
    r = run("Every other Tuesday at 9 am, call me to take out the recycling.")
    assert r.recurrence_rule == "FREQ=WEEKLY;INTERVAL=2;BYDAY=TU"
    assert r.event_time.isoformat() == "2026-07-28T09:00:00-04:00"


def test_next_friday():
    r = run("Next Friday at noon remind me to submit the report.")
    assert r.event_time.isoformat() == "2026-08-07T12:00:00-04:00"


def test_bare_at_three_is_flagged():
    r = run("At three, remind me to stretch")
    assert r.event_time is not None
    assert any("could be" in a.message for a in r.ambiguities)


def test_before_my_meeting_needs_time():
    r = run("Five minutes before my meeting")
    assert r.event_time is None
    assert any("meeting" in a.message for a in r.ambiguities)


def test_this_evening_proposes_and_flags():
    r = run("This evening remind me to call mom")
    assert r.event_time.hour == 19
    assert any("approximate" in a.message for a in r.ambiguities)


def test_midnight():
    r = run("At midnight remind me to take my meds")
    assert r.event_time.isoformat() == "2026-07-28T00:00:00-04:00"


def test_tomorrow_afternoon_flags():
    r = run("Tomorrow afternoon remind me to email Sam")
    assert r.event_time.hour == 15
    assert any(a.field == "eventTime" for a in r.ambiguities)


def test_dst_fall_back_boundary():
    # Nov 1, 2026 is the US fall-back date. Saying this on Oct 31 at noon EDT:
    now = datetime(2026, 10, 31, 16, 0)  # 12:00 EDT
    r = run("Tomorrow at 3 pm remind me to rake the leaves", now=now)
    assert r.event_time.isoformat() == "2026-11-01T15:00:00-05:00"  # EST after fall back
    assert r.event_time.tzname() == "EST"


def test_dst_spring_forward_boundary():
    now = datetime(2026, 3, 7, 17, 0)  # Mar 7, 12:00 EST; Mar 8 springs forward
    r = run("Tomorrow at 3 pm remind me to stretch", now=now)
    assert r.event_time.isoformat() == "2026-03-08T15:00:00-04:00"  # EDT after spring forward


def test_uses_user_timezone():
    r = run("Tomorrow at 9 am remind me to journal", tz="Europe/Paris")
    assert r.event_time.utcoffset().total_seconds() == 2 * 3600  # CEST


def test_follow_up_after_snooze_phrase():
    r = run("If I snooze, call me again in fifteen minutes. Remind me to write at 6 pm tonight.")
    assert r.follow_up_minutes == 15
    assert r.event_time.hour == 18

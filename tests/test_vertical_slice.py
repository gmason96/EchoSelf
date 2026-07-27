"""The end-to-end vertical slice (spec section 20/24):

register -> verify phone -> enroll voice -> natural-language reminder ->
confirm -> advance clock -> simulated call -> "call me again in ten minutes"
-> follow-up scheduled -> advance clock -> follow-up call -> "I'm putting my
shoes on now" -> commitment recorded + reminder completed -> history shows
both calls, transcripts, and tool actions.
"""

import base64

from conftest import advance, tick


def enroll_voice(client):
    r = client.post("/v1/voice/enrollment", json={"consent_to_cloning": True})
    assert r.status_code == 200, r.text
    enrollment_id = r.json()["enrollment_id"]
    fake_audio = base64.b64encode(b"RIFF....WAVEfake-audio-bytes" * 100).decode()
    for prompt in ("neutral", "motivational", "question"):
        r = client.post(f"/v1/voice/enrollment/{enrollment_id}/samples", json={
            "prompt_key": prompt, "mime_type": "audio/wav", "audio_base64": fake_audio,
        })
        assert r.status_code == 200, r.text
    r = client.post(f"/v1/voice/enrollment/{enrollment_id}/complete")
    assert r.status_code == 200, r.text
    return enrollment_id


def test_full_demo_flow(user):
    client = user

    # Voice enrollment with explicit consent.
    enroll_voice(client)
    profile = client.get("/v1/voice/profile").json()
    assert profile["status"] == "READY"
    assert not profile["fallback_voice"]

    # Natural-language reminder.
    r = client.post("/v1/reminders/interpret", json={
        "text": "I want to run tomorrow at 3 p.m. Call me five minutes before, "
                "and if I'm not ready, call me again in ten minutes."
    })
    assert r.status_code == 200, r.text
    proposal = r.json()
    assert proposal["ambiguities"] == []
    assert "3:00 PM" in proposal["confirmation_text"]

    # Confirm -> create.
    r = client.post("/v1/reminders", json={
        "title": proposal["title"], "action": proposal["action"],
        "event_time": proposal["event_time"], "first_call_time": proposal["first_call_time"],
        "recurrence_rule": proposal["recurrence_rule"],
        "follow_up_minutes": proposal["follow_up_minutes"],
        "max_follow_ups": proposal["max_follow_ups"],
    })
    assert r.status_code == 201, r.text
    reminder = r.json()
    assert reminder["status"] == "SCHEDULED"

    # Not ringing yet.
    tick(client)
    assert client.get("/v1/sim/incoming").json()["ringing"] is False

    # Advance exactly to the first call time (tomorrow 2:55pm local).
    from datetime import datetime

    now_utc = datetime.fromisoformat(client.get("/v1/dev/clock").json()["now_utc"])
    call_at = datetime.fromisoformat(proposal["first_call_time"])
    advance(client, int((call_at - now_utc).total_seconds()) + 2)
    incoming = client.get("/v1/sim/incoming").json()
    assert incoming["ringing"], incoming
    call_id = incoming["active"]["call_id"]

    # Answer: the AI must disclose itself and state the reminder.
    r = client.post(f"/v1/sim/calls/{call_id}/answer")
    assert r.status_code == 200, r.text
    opening = r.json()["say"]
    assert "EchoSelf AI reminder" in opening
    assert "Farris" in opening

    # Snooze verbally.
    r = client.post(f"/v1/sim/calls/{call_id}/turn",
                    json={"text": "I'm finishing work. Call me again in ten minutes."})
    assert r.status_code == 200, r.text
    result = r.json()
    assert result["call_over"] is True
    assert result["outcome"] == "SNOOZED"
    assert any(t["name"] == "scheduleFollowUpCall" and t["ok"] for t in result["tools"])
    assert "I'll call you again at" in result["say"]

    # Reminder is snoozed; a follow-up run is queued.
    assert client.get(f"/v1/reminders/{reminder['id']}").json()["status"] == "SNOOZED"
    calls = client.get("/v1/calls").json()
    queued = [c for c in calls if c["status"] == "QUEUED"]
    assert len(queued) == 1
    assert queued[0]["attempt_number"] == 2

    # Ten minutes later: the follow-up rings.
    advance(client, 600)
    incoming = client.get("/v1/sim/incoming").json()
    assert incoming["ringing"], incoming
    call2_id = incoming["active"]["call_id"]
    assert call2_id != call_id

    r = client.post(f"/v1/sim/calls/{call2_id}/answer")
    assert "Calling back" in r.json()["say"] or "EchoSelf" in r.json()["say"]

    # Commit + complete.
    r = client.post(f"/v1/sim/calls/{call2_id}/turn",
                    json={"text": "I'm putting my shoes on now."})
    result = r.json()
    assert result["call_over"] is True
    assert result["outcome"] == "COMPLETED"
    tools = {t["name"] for t in result["tools"]}
    assert "recordUserCommitment" in tools and "markReminderComplete" in tools

    # Final state: reminder completed, commitment kept.
    assert client.get(f"/v1/reminders/{reminder['id']}").json()["status"] == "COMPLETED"
    commitments = client.get("/v1/commitments").json()
    assert len(commitments) == 1
    assert commitments[0]["status"] == "KEPT"
    assert "shoes" in commitments[0]["statement"]

    # History: two completed calls with transcripts and tool actions.
    calls = client.get("/v1/calls").json()
    done = [c for c in calls if c["status"] == "COMPLETED"]
    assert len(done) == 2
    transcript = client.get(f"/v1/calls/{call_id}/transcript").json()
    speakers = [t["speaker"] for t in transcript]
    assert "assistant" in speakers and "user" in speakers
    assert any(t["tool_calls"] for t in transcript)

    # Dashboard reflects the outcome.
    dash = client.get("/v1/dashboard").json()
    assert dash["completion_rate"] == 1.0

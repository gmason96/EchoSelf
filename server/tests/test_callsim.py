"""M5: full-pipeline E2E with zero real calls — purchase → handoff → schedule
→ simulated call → consent → encrypted recording → transcript → redaction →
stories. Plus every one of THE MOTHER's failure modes."""

import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from continuity.db import system_session, tenant_session
from continuity.domain import statemachine as sm
from continuity.models import (
    Call,
    ConsentEvent,
    Interview,
    Recording,
    Redaction,
    Story,
    Transcript,
)
from continuity.providers.registry import objectstore
from continuity.services import callflow, pipeline
from continuity.sim import personas
from tests.conftest import buy_and_intake

pytestmark = pytest.mark.callsim


def _scheduled_interview(client, fake_payments, n=1):
    fam, _ = buy_and_intake(client, fake_payments)
    overview = client.get("/api/family/overview").json()
    iid = next(i["id"] for i in overview["interviews"] if i["n"] == n)
    client.post(f"/api/family/interviews/{iid}/handoff-sent")
    client.post(f"/api/family/interviews/{iid}/handoff-confirmed")
    when = datetime.now(UTC) + timedelta(days=2)
    local = when.astimezone(ZoneInfo("America/Chicago"))
    r = client.post(f"/api/family/interviews/{iid}/schedule",
                    json={"date": local.strftime("%Y-%m-%d"), "time": "10:00"})
    assert r.status_code == 200, r.text
    return fam, uuid.UUID(iid)


def _run_call(fam, iid, persona):
    with tenant_session(fam) as db:
        iv = db.get(Interview, iid)
        call = callflow.run_simulated_call(db, iv, persona)
        call_id = call.id
    return call_id


def test_golden_path_full_pipeline(client, fake_payments):
    fam, iid = _scheduled_interview(client, fake_payments)
    call_id = _run_call(fam, iid, personas.NervousDorothy())

    with tenant_session(fam) as db:
        call = db.get(Call, call_id)
        assert call.disposition == "completed"
        iv = db.get(Interview, iid)
        assert iv.state == sm.COMPLETED and iv.completed_at is not None
        rec = db.execute(select(Recording).where(
            Recording.call_id == call_id)).scalar_one()
        assert rec.encrypted and rec.byte_size > 1000
        # consent came BEFORE the recording — ordering is queryable
        consent = db.execute(select(ConsentEvent).where(
            ConsentEvent.call_id == call_id,
            ConsentEvent.kind == "granted")).scalar_one()
        assert "okay" in consent.transcript_text.lower()

        # encrypted at rest: raw file on disk must NOT contain WAV magic
        store = objectstore()
        raw = (store.root / rec.object_key).read_bytes()
        assert b"RIFF" not in raw[:16]
        assert store.get(rec.object_key)[:4] == b"RIFF"  # decrypts to real audio

        transcript = pipeline.process_recording(db, rec.id)
        assert transcript.status == "qa_pending"
        assert "icebox" in transcript.full_text.lower()

        stories = db.execute(select(Story)).scalars().all()
        assert len(stories) >= 2
        assert all(s.chapter == "life_map" and s.status == "qa_pending"
                   for s in stories)

        # Dorothy's revocation was honored: June is gone from text AND audio.
        red = db.execute(select(Redaction)).scalars().all()
        assert len(red) == 1 and red[0].reason == "consent_revoked"
        assert "june" not in transcript.full_text.lower()
        assert "[removed at the storyteller's request]" in transcript.full_text
        rec2 = db.execute(select(Recording).where(
            Recording.call_id == call_id)).scalar_one()
        assert rec2.object_key.endswith(".redacted.wav")
        assert store.get(rec2.object_key)[:4] == b"RIFF"


def test_declined_consent_persists_no_audio_anywhere(client, fake_payments):
    fam, iid = _scheduled_interview(client, fake_payments)
    call_id = _run_call(fam, iid, personas.ConsentDecliner())
    with tenant_session(fam) as db:
        call = db.get(Call, call_id)
        assert call.disposition == "declined_consent"
        assert db.get(Interview, iid).state == sm.ABORTED_NO_CONSENT
        assert db.execute(select(Recording)).scalars().all() == []
        declined = db.execute(select(ConsentEvent)).scalars().one()
        assert declined.kind == "declined"
    assert objectstore().list_prefix(f"families/{fam}") == []  # zero bytes stored


def test_ambiguous_consent_is_treated_as_no(client, fake_payments):
    fam, iid = _scheduled_interview(client, fake_payments)
    _run_call(fam, iid, personas.AmbiguousConsent())
    with tenant_session(fam) as db:
        assert db.get(Interview, iid).state == sm.ABORTED_NO_CONSENT
        assert db.execute(select(Recording)).scalars().all() == []


def test_midcall_hangup_keeps_partial_audio_and_rebooks(client, fake_payments):
    fam, iid = _scheduled_interview(client, fake_payments)
    call_id = _run_call(fam, iid, personas.MidCallHangup())
    with tenant_session(fam) as db:
        call = db.get(Call, call_id)
        assert call.disposition == "hangup_mid"
        iv = db.get(Interview, iid)
        assert iv.state == sm.DROPPED_MIDCALL
        rec = db.execute(select(Recording)).scalars().one()  # partial audio kept
        assert rec.byte_size > 0
        # triage path: dropped_midcall → rebooking → scheduled again
        from continuity.services import scheduling
        scheduling.start_rebooking(db, iv, actor_type="staff", actor_id=None,
                                   reason="line died; buyer says mom fine, rebook")
        assert iv.state == sm.REBOOKING


def test_robot_skeptic_flags_call_and_still_completes(client, fake_payments):
    fam, iid = _scheduled_interview(client, fake_payments)
    call_id = _run_call(fam, iid, personas.RobotSkeptic())
    with tenant_session(fam) as db:
        call = db.get(Call, call_id)
        assert call.robot_suspicion is True   # surfaced for human follow-up
        assert call.disposition == "completed"


def test_landline_quality_flag_rides_the_pipeline(client, fake_payments):
    fam, iid = _scheduled_interview(client, fake_payments)
    call_id = _run_call(fam, iid, personas.LandlineLois())
    with tenant_session(fam) as db:
        call = db.get(Call, call_id)
        assert call.quality_flag == "landline_degraded"
        rec = db.execute(select(Recording)).scalars().one()
        transcript = pipeline.process_recording(db, rec.id)
        assert transcript is not None  # degraded audio still transcribable


def test_silent_sam_gets_held_silences_not_topic_churn(client, fake_payments):
    fam, iid = _scheduled_interview(client, fake_payments)
    call_id = _run_call(fam, iid, personas.SilentSam())
    with tenant_session(fam) as db:
        rec = db.execute(select(Recording).where(
            Recording.call_id == call_id)).scalar_one()
        pipeline.process_recording(db, rec.id)
        t = db.execute(select(Transcript)).scalars().one()
        holds = [s for s in t.segments
                 if s["speaker"] == "interviewer" and s["kind"] == "hold"]
        assert len(holds) >= 2      # the engine held both silences
        assert any(s["text"] == "Mm." for s in holds)


def test_call_requires_schedulable_state(client, fake_payments):
    fam, _ = buy_and_intake(client, fake_payments)
    with tenant_session(fam) as db:
        iv = db.execute(select(Interview).where(Interview.n == 1)).scalar_one()
        with pytest.raises(callflow.CallflowError, match="not callable"):
            callflow.run_simulated_call(db, iv, personas.NervousDorothy())


def test_recording_without_consent_is_unrepresentable_even_by_bug(client,
                                                                  fake_payments):
    """Belt-and-braces proof: bypass the orchestrator entirely and try to
    insert a Recording with no consent — the DATABASE refuses."""
    _fam, iid = _scheduled_interview(client, fake_payments)
    with system_session() as db:
        iv = db.get(Interview, iid)
        call = Call(family_id=iv.family_id, interview_id=iv.id, provider="sim")
        db.add(call)
        db.flush()
        db.add(Recording(family_id=iv.family_id, call_id=call.id,
                         object_key="families/x/forged.wav"))
        with pytest.raises(Exception, match="no granted consent"):
            db.flush()
        db.rollback()  # leave the fixture session clean for teardown

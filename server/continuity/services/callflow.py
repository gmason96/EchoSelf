"""CallOrchestrator: one simulated (or, in production, real) call, end to end,
with consent as a hard gate between the conversation and any persisted audio."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..domain import statemachine as sm
from ..models import Call, ConsentEvent, Interview, Person, Recording
from ..providers.objectstore import checksum as sha256
from ..providers.registry import objectstore
from ..providers.telephony import Persona, SimTelephony
from . import audit, scheduling
from .interviewer import EngineConfig, InterviewerEngine


class CallflowError(Exception):
    pass


def run_simulated_call(db: Session, interview: Interview, persona: Persona,
                       *, config: EngineConfig | None = None) -> Call:
    if interview.state not in (sm.SCHEDULED, sm.REMINDED):
        raise CallflowError(f"interview not callable in state {interview.state}")
    storyteller = db.get(Person, interview.storyteller_id)
    buyer = db.execute(select(Person).where(
        Person.family_id == interview.family_id,
        Person.role == "buyer")).scalar_one()
    assert storyteller is not None

    call = Call(family_id=interview.family_id, interview_id=interview.id,
                provider="sim", provider_call_id=f"sim_{uuid.uuid4().hex[:12]}",
                started_at=datetime.now(UTC))
    db.add(call)
    db.flush()
    scheduling.transition(db, interview, sm.IN_PROGRESS, actor_type="system",
                          actor_id=None, reason="call connected")

    engine = InterviewerEngine(
        session_n=interview.n,
        storyteller_name=storyteller.preferred_name or storyteller.display_name.split()[0],
        buyer_name=buyer.display_name.split()[0],
        wish_asked=[w.strip() for w in (storyteller.wish_asked or "").split(";") if w.strip()],
        topics_avoid=[w.strip() for w in (storyteller.topics_avoid or "").split(";") if w.strip()],
        config=config or EngineConfig(),
    )
    result = SimTelephony().conduct_call(engine, persona)

    call.ended_at = datetime.now(UTC)
    call.robot_suspicion = result.robot_suspicion
    call.quality_flag = result.quality_flag

    if not result.consent_granted:
        call.disposition = "declined_consent"
        db.add(ConsentEvent(family_id=interview.family_id, call_id=call.id,
                            kind="declined", at_seconds=result.consent_at_s,
                            transcript_text=result.consent_reply))
        scheduling.transition(db, interview, sm.ABORTED_NO_CONSENT,
                              actor_type="system", actor_id=None,
                              reason="consent declined on tape")
        audit.record(db, family_id=interview.family_id, actor_type="system",
                     actor_id=None, action="call.no_consent",
                     object_type="call", object_id=str(call.id))
        db.flush()
        return call  # NOTHING persisted to the object store. Not even metadata.

    # Consent first — the DB trigger will refuse the recording otherwise.
    db.add(ConsentEvent(family_id=interview.family_id, call_id=call.id,
                        kind="granted", at_seconds=result.consent_at_s,
                        transcript_text=result.consent_reply))
    for r in result.revocations:
        db.add(ConsentEvent(family_id=interview.family_id, call_id=call.id,
                            kind="revoke_segment", at_seconds=r["start_s"],
                            transcript_text=str(r["about"])))
    db.flush()

    store = objectstore()
    base = f"families/{interview.family_id}/recordings/{call.id}"
    store.put(f"{base}.wav", result.audio_wav)
    store.put(f"{base}.sidecar.json", result.sidecar_json())
    db.add(Recording(family_id=interview.family_id, call_id=call.id,
                     object_key=f"{base}.wav", duration_seconds=result.duration_s,
                     byte_size=len(result.audio_wav),
                     checksum=sha256(result.audio_wav), encrypted=True))
    db.flush()

    if result.hangup_mid:
        call.disposition = "hangup_mid"
        scheduling.transition(db, interview, sm.DROPPED_MIDCALL,
                              actor_type="system", actor_id=None,
                              reason="line lost mid-call; partial audio kept under consent")
    else:
        call.disposition = "completed"
        interview.minutes = int(result.duration_s // 60)
        scheduling.transition(db, interview, sm.COMPLETED, actor_type="system",
                              actor_id=None, reason="session completed")
    audit.record(db, family_id=interview.family_id, actor_type="system",
                 actor_id=None, action="call.finished", object_type="call",
                 object_id=str(call.id))
    db.flush()
    return call

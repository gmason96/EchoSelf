"""Phone verification, voice enrollment, preferences, goals, privacy/deletion."""

from __future__ import annotations

import base64
import logging
import os
import secrets
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy import delete as sa_delete
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import CONSENT_VERSION, clock
from ..config import get_settings
from ..db import get_db
from ..models import (
    CallRun,
    CallTurn,
    Commitment,
    ConsentRecord,
    Goal,
    PhoneNumber,
    PhoneStatus,
    Reminder,
    ReminderOccurrence,
    User,
    UserPreferences,
    VoiceProfile,
    VoiceProfileStatus,
    VoiceSample,
)
from ..observability import log, mask_phone
from ..providers import get_telephony_provider, get_voice_provider
from ..security import hash_secret, sign_media_url, verify_media_sig, verify_secret
from ..domain.states import audit
from .deps import client_ip, current_user, limit
from .schemas import (
    GoalIn,
    GoalPatchIn,
    PhoneConfirmIn,
    PhoneStartIn,
    PreferencesPatchIn,
    VoiceEnrollmentStartIn,
    VoiceSampleIn,
)

logger = logging.getLogger("echoself.api.account")
router = APIRouter(prefix="/v1", tags=["account"])

VOICE_PROMPTS = [
    {"key": "neutral", "text": "Hi, it's me. I'm recording this so my reminders sound like me."},
    {"key": "motivational", "text": "Come on — we said we'd do this today. Let's get moving!"},
    {"key": "question", "text": "Are you ready to start, or do you need a few more minutes?"},
    {"key": "numbers", "text": "Three, five, ten, fifteen, twenty, forty-five, ninety."},
    {"key": "dates", "text": "Tuesday, July twenty-eighth at three p.m. Friday at noon. Midnight."},
    {"key": "emotion", "text": "Yes! That's exactly what I'm talking about. Okay, deep breath."},
    {"key": "pacing", "text": "Slow and steady wins the race. Quick-quick-quick, let's go, go, go!"},
]


# ---------------------------------------------------------------- phone


@router.post("/phone/start-verification")
def start_verification(body: PhoneStartIn, request: Request,
                       user: User = Depends(current_user), db: Session = Depends(get_db)):
    limit(request, "phone_start", 5)
    provider = get_telephony_provider()
    start = provider.start_verification(body.e164)
    phone = db.execute(select(PhoneNumber).where(PhoneNumber.user_id == user.id)).scalar_one_or_none()
    if phone is None:
        phone = PhoneNumber(user_id=user.id)
        db.add(phone)
    phone.e164 = body.e164
    phone.country = body.country
    phone.status = PhoneStatus.PENDING
    phone.verified_at = None
    phone.verification_attempts = 0
    phone.verification_expires_at = clock.now(db) + timedelta(minutes=10)
    # Sim provider verifies locally against a hash; real providers verify remotely.
    phone.verification_code_hash = (
        hash_secret(start.debug_code) if start.debug_code else f"provider:{start.verification_id}"
    )
    db.flush()
    log(logger, logging.INFO, "phone verification started",
        user_id=user.id, phone=mask_phone(body.e164))
    out = {"ok": True, "phone_masked": mask_phone(body.e164)}
    if get_settings().is_local and start.debug_code:
        out["debug_code"] = start.debug_code  # local mode only: no SMS is sent
    return out


@router.post("/phone/confirm-verification")
def confirm_verification(body: PhoneConfirmIn, request: Request,
                         user: User = Depends(current_user), db: Session = Depends(get_db)):
    limit(request, "phone_confirm", 10)
    phone = db.execute(select(PhoneNumber).where(PhoneNumber.user_id == user.id)).scalar_one_or_none()
    if phone is None or not phone.verification_code_hash:
        raise HTTPException(status_code=400, detail="No verification in progress.")
    now = clock.now(db)
    if phone.verification_expires_at and now > phone.verification_expires_at:
        raise HTTPException(status_code=400, detail="Verification code expired. Start again.")
    phone.verification_attempts += 1
    if phone.verification_attempts > 5:
        raise HTTPException(status_code=429, detail="Too many attempts. Start verification again.")
    if not body.consent_to_calls:
        raise HTTPException(
            status_code=400,
            detail="You must consent to receive automated EchoSelf calls at this number.",
        )
    if phone.verification_code_hash.startswith("provider:"):
        verification_id = phone.verification_code_hash.split(":", 1)[1]
        ok = get_telephony_provider().check_verification(verification_id, body.code)
    else:
        ok = verify_secret(body.code, phone.verification_code_hash)
    if not ok:
        raise HTTPException(status_code=400, detail="That code doesn't match.")
    phone.status = PhoneStatus.VERIFIED
    phone.verified_at = now
    phone.call_consent_at = now
    phone.consent_version = CONSENT_VERSION
    phone.verification_code_hash = None
    db.add(ConsentRecord(
        user_id=user.id, type="AUTOMATED_CALLS", version=CONSENT_VERSION,
        ip_address=client_ip(request), user_agent=request.headers.get("user-agent", "")[:256],
    ))
    audit(db, "phone.verified", user_id=user.id, entity_type="PhoneNumber", entity_id=phone.id)
    return {"ok": True, "phone_masked": mask_phone(phone.e164), "verified": True}


@router.delete("/phone")
def delete_phone(user: User = Depends(current_user), db: Session = Depends(get_db)):
    phone = db.execute(select(PhoneNumber).where(PhoneNumber.user_id == user.id)).scalar_one_or_none()
    if phone:
        phone.status = PhoneStatus.REMOVED
        phone.verified_at = None
        phone.call_consent_at = None
        audit(db, "phone.removed", user_id=user.id, entity_type="PhoneNumber", entity_id=phone.id)
    return {"ok": True}


# ---------------------------------------------------------------- voice


@router.post("/voice/enrollment")
def start_enrollment(body: VoiceEnrollmentStartIn, request: Request,
                     user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not body.consent_to_cloning:
        raise HTTPException(
            status_code=400,
            detail="Explicit consent is required before any voice sample is uploaded.",
        )
    phone = db.execute(select(PhoneNumber).where(PhoneNumber.user_id == user.id)).scalar_one_or_none()
    if phone is None or phone.status != PhoneStatus.VERIFIED:
        raise HTTPException(
            status_code=400, detail="Verify your phone number before enrolling a voice."
        )
    existing = db.execute(
        select(VoiceProfile).where(
            VoiceProfile.user_id == user.id, VoiceProfile.deleted_at.is_(None)
        )
    ).scalars().first()
    if existing and existing.status == VoiceProfileStatus.READY:
        raise HTTPException(status_code=409, detail="You already have a voice profile.")
    now = clock.now(db)
    profile = existing or VoiceProfile(user_id=user.id, provider=get_voice_provider().name)
    profile.status = VoiceProfileStatus.ENROLLING
    profile.consented_at = now
    db.add(profile)
    db.flush()
    db.add(ConsentRecord(
        user_id=user.id, type="VOICE_CLONING", version=CONSENT_VERSION,
        ip_address=client_ip(request), user_agent=request.headers.get("user-agent", "")[:256],
    ))
    audit(db, "voice.enrollment_started", user_id=user.id,
          entity_type="VoiceProfile", entity_id=profile.id)
    return {"enrollment_id": profile.id, "prompts": VOICE_PROMPTS,
            "min_samples": get_settings().min_voice_samples}


@router.post("/voice/enrollment/{enrollment_id}/samples")
def upload_sample(enrollment_id: str, body: VoiceSampleIn,
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    settings = get_settings()
    profile = db.get(VoiceProfile, enrollment_id)
    if profile is None or profile.user_id != user.id or profile.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Enrollment not found.")
    if profile.status != VoiceProfileStatus.ENROLLING:
        raise HTTPException(status_code=400, detail="Enrollment is not open.")
    try:
        blob = base64.b64decode(body.audio_base64, validate=True)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid audio payload.") from None
    if not blob or len(blob) > settings.max_voice_sample_bytes:
        raise HTTPException(status_code=413, detail="Audio sample is empty or too large.")
    ext = {"audio/webm": "webm", "audio/wav": "wav", "audio/mpeg": "mp3",
           "audio/mp4": "m4a", "audio/ogg": "ogg"}[body.mime_type]
    rel = f"voice/{profile.id}/{uuid.uuid4().hex}.{ext}"
    path = os.path.join(settings.media_dir, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(blob)
    db.add(VoiceSample(profile_id=profile.id, prompt_key=body.prompt_key,
                       media_path=rel, mime_type=body.mime_type, size_bytes=len(blob)))
    profile.sample_count += 1
    return {
        "ok": True,
        "sample_count": profile.sample_count,
        "playback_url": sign_media_url(rel),
        "remaining": max(0, settings.min_voice_samples - profile.sample_count),
    }


@router.post("/voice/enrollment/{enrollment_id}/complete")
def complete_enrollment(enrollment_id: str,
                        user: User = Depends(current_user), db: Session = Depends(get_db)):
    settings = get_settings()
    profile = db.get(VoiceProfile, enrollment_id)
    if profile is None or profile.user_id != user.id or profile.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Enrollment not found.")
    if profile.sample_count < settings.min_voice_samples:
        raise HTTPException(
            status_code=400,
            detail=f"Record at least {settings.min_voice_samples} samples first.",
        )
    samples = db.execute(
        select(VoiceSample).where(VoiceSample.profile_id == profile.id)
    ).scalars().all()
    paths = [os.path.join(settings.media_dir, s.media_path) for s in samples]
    provider = get_voice_provider()
    try:
        profile.provider_voice_id = provider.create_voice(user_id=user.id, sample_paths=paths)
        profile.provider = provider.name
        profile.status = VoiceProfileStatus.READY
    except Exception as exc:
        profile.status = VoiceProfileStatus.FAILED
        log(logger, logging.ERROR, "voice enrollment failed", user_id=user.id, error=str(exc))
        raise HTTPException(
            status_code=502, detail="Voice provider failed; the fallback voice remains active."
        ) from None
    audit(db, "voice.profile_ready", user_id=user.id,
          entity_type="VoiceProfile", entity_id=profile.id)
    return {"ok": True, "status": profile.status}


@router.get("/voice/profile")
def voice_profile(user: User = Depends(current_user), db: Session = Depends(get_db)):
    profile = db.execute(
        select(VoiceProfile).where(
            VoiceProfile.user_id == user.id, VoiceProfile.deleted_at.is_(None)
        )
    ).scalars().first()
    if profile is None:
        return {"status": "NONE", "fallback_voice": True}
    return {
        "id": profile.id,
        "status": profile.status,
        "provider": profile.provider,
        "sample_count": profile.sample_count,
        "consented_at": profile.consented_at,
        "fallback_voice": profile.status != VoiceProfileStatus.READY,
    }


@router.delete("/voice/profile")
def delete_voice_profile(user: User = Depends(current_user), db: Session = Depends(get_db)):
    settings = get_settings()
    profiles = db.execute(
        select(VoiceProfile).where(
            VoiceProfile.user_id == user.id, VoiceProfile.deleted_at.is_(None)
        )
    ).scalars().all()
    for profile in profiles:
        if profile.provider_voice_id:
            try:  # permanent provider-side deletion where supported
                get_voice_provider().delete_voice(profile.provider_voice_id)
            except Exception as exc:
                log(logger, logging.WARNING, "provider voice delete failed",
                    voice_id=profile.provider_voice_id, error=str(exc))
        for sample in db.execute(
            select(VoiceSample).where(VoiceSample.profile_id == profile.id)
        ).scalars():
            try:
                os.remove(os.path.join(settings.media_dir, sample.media_path))
            except FileNotFoundError:
                pass
            db.delete(sample)
        profile.status = VoiceProfileStatus.DELETED
        profile.provider_voice_id = None
        profile.deleted_at = clock.now(db)
        audit(db, "voice.profile_deleted", user_id=user.id,
              entity_type="VoiceProfile", entity_id=profile.id)
    return {"ok": True}


@router.get("/media/{path:path}")
def serve_media(path: str, expires: str = "", sig: str = ""):
    """Voice samples are never public: access requires a short-lived signed URL."""
    if not verify_media_sig(path, expires, sig):
        raise HTTPException(status_code=403, detail="Invalid or expired media link.")
    full = os.path.normpath(os.path.join(get_settings().media_dir, path))
    if not full.startswith(os.path.normpath(get_settings().media_dir)) or not os.path.exists(full):
        raise HTTPException(status_code=404, detail="Not found.")
    return FileResponse(full)


# ---------------------------------------------------------------- preferences


@router.get("/preferences")
def get_preferences(user: User = Depends(current_user), db: Session = Depends(get_db)):
    prefs = db.get(UserPreferences, user.id) or UserPreferences(user_id=user.id)
    return {
        "motivation_style": prefs.motivation_style,
        "quiet_hours_start": prefs.quiet_hours_start,
        "quiet_hours_end": prefs.quiet_hours_end,
        "default_call_offset_minutes": prefs.default_call_offset_minutes,
        "maximum_follow_ups": prefs.maximum_follow_ups,
        "record_calls": prefs.record_calls,
        "store_transcripts": prefs.store_transcripts,
        "timezone": user.timezone,
        "opted_out_all_calls": user.opted_out_all_calls,
    }


@router.patch("/preferences")
def patch_preferences(body: PreferencesPatchIn,
                      user: User = Depends(current_user), db: Session = Depends(get_db)):
    prefs = db.get(UserPreferences, user.id)
    if prefs is None:
        prefs = UserPreferences(user_id=user.id)
        db.add(prefs)
    for field in ("motivation_style", "default_call_offset_minutes", "maximum_follow_ups",
                  "record_calls", "store_transcripts"):
        value = getattr(body, field)
        if value is not None:
            setattr(prefs, field, value)
    if body.clear_quiet_hours:
        prefs.quiet_hours_start = prefs.quiet_hours_end = None
    else:
        if body.quiet_hours_start is not None:
            prefs.quiet_hours_start = body.quiet_hours_start
        if body.quiet_hours_end is not None:
            prefs.quiet_hours_end = body.quiet_hours_end
    if body.timezone is not None:
        user.timezone = body.timezone
    if body.opted_out_all_calls is not None:
        user.opted_out_all_calls = body.opted_out_all_calls
        audit(db, "user.call_opt_out_changed", user_id=user.id, value=body.opted_out_all_calls)
    return get_preferences(user, db)


# ---------------------------------------------------------------- goals


@router.post("/goals")
def create_goal(body: GoalIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    goal = Goal(user_id=user.id, title=body.title, reason=body.reason,
                target_date=body.target_date.replace(tzinfo=None) if body.target_date else None)
    db.add(goal)
    db.flush()
    return {"id": goal.id, "title": goal.title, "reason": goal.reason,
            "target_date": goal.target_date, "status": goal.status}


@router.get("/goals")
def list_goals(user: User = Depends(current_user), db: Session = Depends(get_db)):
    goals = db.execute(
        select(Goal).where(Goal.user_id == user.id, Goal.deleted_at.is_(None))
        .order_by(Goal.created_at.desc())
    ).scalars().all()
    return [{"id": g.id, "title": g.title, "reason": g.reason,
             "target_date": g.target_date, "status": g.status} for g in goals]


@router.patch("/goals/{goal_id}")
def patch_goal(goal_id: str, body: GoalPatchIn,
               user: User = Depends(current_user), db: Session = Depends(get_db)):
    goal = db.get(Goal, goal_id)
    if goal is None or goal.user_id != user.id or goal.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Goal not found.")
    for field in ("title", "reason", "status"):
        value = getattr(body, field)
        if value is not None:
            setattr(goal, field, value)
    if body.target_date is not None:
        goal.target_date = body.target_date.replace(tzinfo=None)
    return {"id": goal.id, "title": goal.title, "reason": goal.reason,
            "target_date": goal.target_date, "status": goal.status}


@router.delete("/goals/{goal_id}")
def delete_goal(goal_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    goal = db.get(Goal, goal_id)
    if goal is None or goal.user_id != user.id:
        raise HTTPException(status_code=404, detail="Goal not found.")
    goal.deleted_at = clock.now(db)
    return {"ok": True}


# ---------------------------------------------------------------- privacy / deletion


@router.delete("/privacy/transcripts")
def delete_transcripts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    run_ids = db.execute(
        select(CallRun.id)
        .join(ReminderOccurrence, CallRun.occurrence_id == ReminderOccurrence.id)
        .join(Reminder, ReminderOccurrence.reminder_id == Reminder.id)
        .where(Reminder.user_id == user.id)
    ).scalars().all()
    if run_ids:
        db.execute(sa_delete(CallTurn).where(CallTurn.call_run_id.in_(run_ids)))
    audit(db, "privacy.transcripts_deleted", user_id=user.id, count=len(run_ids))
    return {"ok": True, "calls_affected": len(run_ids)}


@router.delete("/account")
def delete_account(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Full account deletion: voice profile (provider-side too), samples,
    transcripts, reminders, phone, then the user row is anonymized."""
    delete_voice_profile(user, db)
    delete_transcripts(user, db)
    for reminder in db.execute(
        select(Reminder).where(Reminder.user_id == user.id)
    ).scalars().all():
        occ_ids = db.execute(
            select(ReminderOccurrence.id).where(ReminderOccurrence.reminder_id == reminder.id)
        ).scalars().all()
        if occ_ids:
            db.execute(sa_delete(Commitment).where(Commitment.occurrence_id.in_(occ_ids)))
            db.execute(sa_delete(CallRun).where(CallRun.occurrence_id.in_(occ_ids)))
            db.execute(sa_delete(ReminderOccurrence).where(ReminderOccurrence.id.in_(occ_ids)))
        db.delete(reminder)
    db.execute(sa_delete(Goal).where(Goal.user_id == user.id))
    db.execute(sa_delete(PhoneNumber).where(PhoneNumber.user_id == user.id))
    user.deleted_at = clock.now(db)
    user.email = f"deleted-{user.id}@deleted.invalid"
    user.name = ""
    user.password_hash = "!deleted"
    audit(db, "account.deleted", user_id=user.id)
    return {"ok": True}

"""Seed a deterministic demo account.

Creates (idempotently):
  - user demo@echoself.example / echoself-demo-123 (timezone America/New_York)
  - verified + consented phone number
  - ready simulated voice profile
  - a goal, and the demo reminder: run tomorrow 3:00 PM, call 2:55 PM,
    one follow-up after 10 minutes.

Run: python3 -m scripts.seed  (or: make seed)
"""

from __future__ import annotations

import sys
from datetime import timedelta

sys.path.insert(0, ".")

from sqlalchemy import select  # noqa: E402

from echoself import CONSENT_VERSION, clock  # noqa: E402
from echoself.db import create_all, session_scope  # noqa: E402
from echoself.domain import reminders as reminder_svc  # noqa: E402
from echoself.models import (  # noqa: E402
    Goal,
    PhoneNumber,
    PhoneStatus,
    Reminder,
    User,
    UserPreferences,
    VoiceProfile,
    VoiceProfileStatus,
)
from echoself.security import hash_secret  # noqa: E402

DEMO_EMAIL = "demo@echoself.example"
DEMO_PASSWORD = "echoself-demo-123"


def main() -> None:
    create_all()
    with session_scope() as db:
        user = db.execute(select(User).where(User.email == DEMO_EMAIL)).scalar_one_or_none()
        if user is None:
            user = User(
                email=DEMO_EMAIL, name="Farris",
                password_hash=hash_secret(DEMO_PASSWORD), timezone="America/New_York",
            )
            db.add(user)
            db.flush()
            db.add(UserPreferences(user_id=user.id))
        now = clock.now(db)

        phone = db.execute(
            select(PhoneNumber).where(PhoneNumber.user_id == user.id)
        ).scalar_one_or_none()
        if phone is None:
            db.add(PhoneNumber(
                user_id=user.id, e164="+15550100042", country="US",
                status=PhoneStatus.VERIFIED, verified_at=now,
                call_consent_at=now, consent_version=CONSENT_VERSION,
            ))

        voice = db.execute(
            select(VoiceProfile).where(VoiceProfile.user_id == user.id)
        ).scalar_one_or_none()
        if voice is None:
            db.add(VoiceProfile(
                user_id=user.id, provider="sim", provider_voice_id="simvoice_demo",
                status=VoiceProfileStatus.READY, consented_at=now, sample_count=3,
            ))

        goal = db.execute(select(Goal).where(Goal.user_id == user.id)).scalar_one_or_none()
        if goal is None:
            goal = Goal(user_id=user.id, title="Run a 10K",
                        reason="I said consistency matters more than intensity.")
            db.add(goal)
            db.flush()

        existing = db.execute(
            select(Reminder).where(Reminder.user_id == user.id, Reminder.deleted_at.is_(None))
        ).scalars().first()
        if existing is None:
            local_now = reminder_svc.to_local(now, user.timezone)
            event_local = (local_now + timedelta(days=1)).replace(
                hour=15, minute=0, second=0, microsecond=0
            )
            event_utc = reminder_svc.to_utc_naive(event_local)
            reminder_svc.create_reminder(
                db, user,
                title="Afternoon run",
                action="change clothes and start your run",
                event_time_utc=event_utc,
                first_call_time_utc=event_utc - timedelta(minutes=5),
                timezone=user.timezone,
                motivation_style="DIRECT",
                max_follow_ups=1,
                follow_up_minutes=10,
                goal_id=goal.id,
            )
    print(f"Seeded demo account: {DEMO_EMAIL} / {DEMO_PASSWORD}")
    print("Demo reminder: run tomorrow 3:00 PM ET — EchoSelf calls at 2:55 PM ET.")


if __name__ == "__main__":
    main()

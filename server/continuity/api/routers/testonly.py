"""Test-only surface. Registered EXCLUSIVELY when CONTINUITY_ENV=test —
app.py refuses to mount it otherwise, and a regression test proves a prod
app has no /api/test routes. Exists so Playwright can drive the full
product through HTTP without reaching into the process."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ...db import system_session, tenant_session
from ...models import Interview, Recording
from ...providers import registry
from ...services import artifacts as artifacts_svc
from ...services import callflow, pipeline
from ...sim import personas as persona_mod

router = APIRouter(prefix="/api/test", tags=["test-only"])

PERSONAS = {
    "dorothy": persona_mod.NervousDorothy,
    "decliner": persona_mod.ConsentDecliner,
    "hangup": persona_mod.MidCallHangup,
    "robot": persona_mod.RobotSkeptic,
    "silent": persona_mod.SilentSam,
    "landline": persona_mod.LandlineLois,
}


@router.get("/outbox")
def outbox() -> list[dict[str, str]]:
    notify = registry.notify()
    return [{"channel": m.channel, "to": m.to, "template": m.template,
             "subject": m.subject, "body": m.body}
            for m in getattr(notify, "sent", [])]


class RunCallIn(BaseModel):
    interview_id: uuid.UUID
    persona: str = "dorothy"


@router.post("/run-call")
def run_call(body: RunCallIn) -> dict[str, str]:
    """Simulated call + pipeline + artifact generation, one shot."""
    if body.persona not in PERSONAS:
        raise HTTPException(400, f"unknown persona {body.persona}")
    with system_session() as db:
        iv = db.get(Interview, body.interview_id)
        if iv is None:
            raise HTTPException(404, "no such interview")
        fam = iv.family_id
    with tenant_session(fam) as db:
        iv = db.get(Interview, body.interview_id)
        call = callflow.run_simulated_call(db, iv, PERSONAS[body.persona]())
        disposition = call.disposition or ""
        if disposition in ("completed", "hangup_mid"):
            from sqlalchemy import select
            rec = db.execute(select(Recording).where(
                Recording.call_id == call.id)).scalar_one()
            pipeline.process_recording(db, rec.id)
            if disposition == "completed":
                artifacts_svc.generate_session_artifacts(db, iv)
    return {"disposition": disposition, "state": iv.state}


class SeedStaffIn(BaseModel):
    email: str
    password: str


@router.post("/seed-staff", status_code=201)
def seed_staff(body: SeedStaffIn) -> dict[str, str]:
    from sqlalchemy import select

    from ...models import Staff
    from ...services.auth import hash_password
    with system_session() as db:
        existing = db.execute(select(Staff).where(
            Staff.email == body.email)).scalar_one_or_none()
        if existing is None:
            db.add(Staff(email=body.email, display_name="E2E Ops",
                         password_hash=hash_password(body.password)))
    return {"status": "ok"}

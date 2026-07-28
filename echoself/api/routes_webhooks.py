"""Provider webhook endpoints (Twilio call status + TwiML voice).

All Twilio webhooks are authenticated with X-Twilio-Signature. In sim mode
these endpoints are inert (the simulator drives state through the sim
routes), but they stay mounted so the contract is always exercised.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..domain import calls as call_svc
from ..domain import scheduling
from ..domain.states import transition_call_run
from ..models import CallRun, CallRunStatus
from ..observability import log, metrics

logger = logging.getLogger("echoself.api.webhooks")
router = APIRouter(prefix="/v1/webhooks", tags=["webhooks"])


async def _verified_form(request: Request) -> dict[str, str]:
    form = {k: str(v) for k, v in (await request.form()).items()}
    settings = get_settings()
    if settings.telephony_provider == "twilio":
        from ..providers.twilio import verify_twilio_signature

        url = settings.public_base_url + str(request.url.path)
        if request.url.query:
            url += "?" + str(request.url.query)
        signature = request.headers.get("X-Twilio-Signature", "")
        if not verify_twilio_signature(url, form, signature):
            log(logger, logging.WARNING, "webhook signature rejected", path=str(request.url.path))
            raise HTTPException(status_code=403, detail="Bad signature")
    elif not settings.is_local:
        raise HTTPException(status_code=403, detail="Webhooks disabled for this provider")
    return form


@router.post("/telephony/status")
async def telephony_status(request: Request, db: Session = Depends(get_db)):
    """Twilio status callbacks: initiated / ringing / answered / completed.
    Duplicate and out-of-order callbacks are tolerated: transitions that are
    no longer valid are ignored (idempotent webhook handling)."""
    form = await _verified_form(request)
    provider_call_id = form.get("CallSid", "")
    status = form.get("CallStatus", "")
    run = db.execute(
        select(CallRun).where(CallRun.provider_call_id == provider_call_id)
    ).scalar_one_or_none()
    if run is None:
        log(logger, logging.WARNING, "status for unknown call", provider_call_id=provider_call_id)
        return {"ok": True}
    metrics.incr("webhooks.telephony_status")

    mapping = {
        "ringing": CallRunStatus.RINGING,
        "in-progress": CallRunStatus.ANSWERED,
        "busy": CallRunStatus.BUSY,
        "no-answer": CallRunStatus.NO_ANSWER,
        "failed": CallRunStatus.FAILED,
    }
    try:
        if status in ("busy", "no-answer"):
            if run.status in (CallRunStatus.DIALING, CallRunStatus.RINGING):
                scheduling.handle_unanswered(db, run, busy=(status == "busy"))
        elif status == "completed":
            if run.status in (CallRunStatus.ANSWERED, CallRunStatus.CONVERSING):
                call_svc.finalize_call(db, run, outcome=run.outcome or "NO_DECISION",
                                       reason="provider_completed")
        elif status in mapping and mapping[status] != run.status:
            transition_call_run(db, run, mapping[status], reason=f"webhook_{status}")
    except Exception as exc:
        # Out-of-order/duplicate webhook: log and acknowledge (Twilio retries otherwise).
        log(logger, logging.INFO, "webhook transition ignored",
            provider_call_id=provider_call_id, status=status, error=str(exc))
    return {"ok": True}


@router.post("/telephony/voice")
async def telephony_voice(request: Request, call_run_id: str = "", db: Session = Depends(get_db)):
    """TwiML for an answered call: greet via <Say>, gather speech, loop turns.
    (The media-streams bridge for cloned-voice audio is a documented
    limitation — this path uses Twilio's TTS with the disclosure intact.)"""
    await _verified_form(request)
    run = db.get(CallRun, call_run_id)
    if run is None:
        raise HTTPException(status_code=404)
    if run.status in (CallRunStatus.DIALING, CallRunStatus.RINGING):
        result = call_svc.answer_call(db, run)
        say = result["say"]
    else:
        form = {k: str(v) for k, v in (await request.form()).items()}
        speech = form.get("SpeechResult", "")
        if speech:
            result = call_svc.user_turn(db, run, speech)
            say = result["say"]
            if result.get("call_over"):
                return Response(
                    content=f"<Response><Say>{_xml(say)}</Say><Hangup/></Response>",
                    media_type="application/xml",
                )
        else:
            say = "Are you still there?"
    action = f"{get_settings().public_base_url}/v1/webhooks/telephony/voice?call_run_id={run.id}"
    twiml = (
        f'<Response><Gather input="speech" action="{action}" method="POST" timeout="6">'
        f"<Say>{_xml(say)}</Say></Gather>"
        f"<Say>I'll let you go. The reminder stays scheduled.</Say><Hangup/></Response>"
    )
    return Response(content=twiml, media_type="application/xml")


@router.post("/telephony/media")
async def telephony_media():
    # Media Streams websocket bridge is a Phase 6 item; documented limitation.
    raise HTTPException(status_code=501, detail="Media streaming not enabled in this build.")


@router.post("/calendar")
async def calendar_webhook():
    raise HTTPException(status_code=501, detail="Calendar integration not enabled in this build.")


def _xml(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))

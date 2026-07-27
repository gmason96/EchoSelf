"""Twilio telephony adapter (REST API via httpx; no SDK dependency).

Activated with TELEPHONY_PROVIDER=twilio plus:
  TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER,
  TWILIO_VERIFY_SERVICE_SID, PUBLIC_BASE_URL (public HTTPS URL for webhooks)

Endpoints used (verified against Twilio's public REST reference):
  - Verify v2:  POST /v2/Services/{sid}/Verifications, /VerificationCheck
  - Calls API:  POST /2010-04-01/Accounts/{sid}/Calls.json
Status callbacks arrive at /v1/webhooks/telephony/status and are
authenticated with X-Twilio-Signature (see verify_twilio_signature).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging

import httpx

from ..config import get_settings
from ..observability import log, mask_phone
from .base import DialResult, VerificationStart

logger = logging.getLogger("echoself.providers.twilio")

_API = "https://api.twilio.com"
_VERIFY = "https://verify.twilio.com"


class TwilioConfigError(RuntimeError):
    pass


class TwilioTelephonyProvider:
    name = "twilio"

    def __init__(self) -> None:
        s = get_settings()
        if not (s.twilio_account_sid and s.twilio_auth_token and s.twilio_from_number):
            raise TwilioConfigError(
                "TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN and TWILIO_FROM_NUMBER are required "
                "for TELEPHONY_PROVIDER=twilio"
            )
        self._sid = s.twilio_account_sid
        self._auth = (s.twilio_account_sid, s.twilio_auth_token)
        self._from = s.twilio_from_number
        self._verify_sid = s.twilio_verify_service_sid
        self._client = httpx.Client(timeout=15.0)

    def start_verification(self, e164: str) -> VerificationStart:
        if not self._verify_sid:
            raise TwilioConfigError("TWILIO_VERIFY_SERVICE_SID is required for phone verification")
        resp = self._client.post(
            f"{_VERIFY}/v2/Services/{self._verify_sid}/Verifications",
            auth=self._auth,
            data={"To": e164, "Channel": "sms"},
        )
        log(logger, logging.INFO, "twilio verification started",
            phone=mask_phone(e164), status_code=resp.status_code)
        resp.raise_for_status()
        return VerificationStart(verification_id=resp.json()["sid"], debug_code=None)

    def check_verification(self, verification_id: str, code: str) -> bool:
        resp = self._client.post(
            f"{_VERIFY}/v2/Services/{self._verify_sid}/VerificationCheck",
            auth=self._auth,
            data={"VerificationSid": verification_id, "Code": code},
        )
        log(logger, logging.INFO, "twilio verification checked", status_code=resp.status_code)
        if resp.status_code >= 400:
            return False
        return resp.json().get("status") == "approved"

    def dial(self, *, to_e164: str, call_run_id: str, callback_base_url: str) -> DialResult:
        status_cb = f"{callback_base_url}/v1/webhooks/telephony/status"
        voice_url = f"{callback_base_url}/v1/webhooks/telephony/voice?call_run_id={call_run_id}"
        resp = self._client.post(
            f"{_API}/2010-04-01/Accounts/{self._sid}/Calls.json",
            auth=self._auth,
            data={
                "To": to_e164,
                "From": self._from,
                "Url": voice_url,
                "StatusCallback": status_cb,
                "StatusCallbackEvent": "initiated ringing answered completed",
                "Timeout": str(get_settings().ring_timeout_seconds),
                "MachineDetection": "Enable",
            },
        )
        log(logger, logging.INFO, "twilio dial", phone=mask_phone(to_e164),
            call_run_id=call_run_id, status_code=resp.status_code)
        if resp.status_code >= 400:
            return DialResult(
                provider_call_id="",
                accepted=False,
                failure_code=f"twilio_{resp.status_code}",
                failure_message=resp.text[:500],
            )
        return DialResult(provider_call_id=resp.json()["sid"], accepted=True)

    def hangup(self, provider_call_id: str) -> None:
        resp = self._client.post(
            f"{_API}/2010-04-01/Accounts/{self._sid}/Calls/{provider_call_id}.json",
            auth=self._auth,
            data={"Status": "completed"},
        )
        log(logger, logging.INFO, "twilio hangup",
            provider_call_id=provider_call_id, status_code=resp.status_code)


def verify_twilio_signature(url: str, params: dict[str, str], signature: str) -> bool:
    """Twilio request validation: HMAC-SHA1 over URL + sorted POST params,
    base64-encoded, compared against X-Twilio-Signature."""
    token = get_settings().twilio_auth_token
    if not token:
        return False
    payload = url + "".join(k + params[k] for k in sorted(params))
    digest = hmac.new(token.encode(), payload.encode(), hashlib.sha1).digest()
    expected = base64.b64encode(digest).decode()
    return hmac.compare_digest(expected, signature or "")

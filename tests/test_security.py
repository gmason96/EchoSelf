"""Security tests: authz, consent enforcement, webhook signatures, deletion."""

import base64
from datetime import datetime, timedelta

from conftest import advance


def _other_user(client):
    r = client.post("/v1/auth/register", json={
        "email": "mallory@example.com", "password": "another-long-password",
        "name": "Mallory", "timezone": "UTC",
    })
    assert r.status_code == 200


def test_unauthenticated_requests_rejected(client):
    for path in ("/v1/auth/me", "/v1/reminders", "/v1/calls", "/v1/preferences",
                 "/v1/voice/profile", "/v1/dashboard"):
        assert client.get(path).status_code == 401
    assert client.post("/v1/reminders/interpret", json={"text": "run at 5 pm"}).status_code == 401


def test_cross_user_resource_access_denied(user):
    client = user
    now = datetime.fromisoformat(client.get("/v1/dev/clock").json()["now_utc"])
    event = (now + timedelta(hours=2)).isoformat()
    r = client.post("/v1/reminders", json={
        "title": "Private thing", "event_time": event, "first_call_time": event,
    })
    reminder_id = r.json()["id"]
    _other_user(client)  # switches the session cookie to Mallory
    assert client.get(f"/v1/reminders/{reminder_id}").status_code == 404
    assert client.post(f"/v1/reminders/{reminder_id}/cancel").status_code == 404
    assert client.get("/v1/reminders").json() == []


def test_calls_require_verified_consented_phone(client):
    r = client.post("/v1/auth/register", json={
        "email": "noverify@example.com", "password": "some-long-password",
        "name": "NoPhone", "timezone": "UTC",
    })
    assert r.status_code == 200
    now = datetime.fromisoformat(client.get("/v1/dev/clock").json()["now_utc"])
    event = (now + timedelta(minutes=1)).isoformat()
    r = client.post("/v1/reminders", json={
        "title": "t", "event_time": event, "first_call_time": event,
    })
    assert r.status_code == 201
    advance(client, 62)
    calls = client.get("/v1/calls").json()
    assert calls[0]["status"] == "FAILED"
    assert calls[0]["failure_code"] == "phone_unverified"


def test_consent_checkbox_required_for_verification(user):
    client = user
    r = client.post("/v1/phone/start-verification", json={"e164": "+15551239999"})
    code = r.json()["debug_code"]
    r = client.post("/v1/phone/confirm-verification",
                    json={"code": code, "consent_to_calls": False})
    assert r.status_code == 400
    assert "consent" in r.json()["detail"].lower()


def test_voice_enrollment_requires_consent_and_verified_phone(client):
    client.post("/v1/auth/register", json={
        "email": "v@example.com", "password": "some-long-password", "timezone": "UTC",
    })
    r = client.post("/v1/voice/enrollment", json={"consent_to_cloning": True})
    assert r.status_code == 400  # no verified phone
    r = client.post("/v1/voice/enrollment", json={"consent_to_cloning": False})
    assert r.status_code == 400  # no consent


def test_twilio_signature_verification():
    from echoself.providers.twilio import verify_twilio_signature

    import base64 as b64
    import hashlib
    import hmac as hm
    import os

    os.environ["TWILIO_AUTH_TOKEN"] = "testtoken123"
    from echoself.config import reset_settings_cache

    reset_settings_cache()
    url = "https://example.com/v1/webhooks/telephony/status"
    params = {"CallSid": "CA123", "CallStatus": "completed"}
    payload = url + "".join(k + params[k] for k in sorted(params))
    good = b64.b64encode(
        hm.new(b"testtoken123", payload.encode(), hashlib.sha1).digest()
    ).decode()
    assert verify_twilio_signature(url, params, good)
    assert not verify_twilio_signature(url, params, "forged")
    assert not verify_twilio_signature(url, {**params, "Extra": "x"}, good)
    del os.environ["TWILIO_AUTH_TOKEN"]
    reset_settings_cache()


def test_media_urls_are_signed_and_expire(user):
    client = user
    r = client.post("/v1/voice/enrollment", json={"consent_to_cloning": True})
    enrollment_id = r.json()["enrollment_id"]
    blob = base64.b64encode(b"fake-audio" * 50).decode()
    r = client.post(f"/v1/voice/enrollment/{enrollment_id}/samples", json={
        "prompt_key": "neutral", "mime_type": "audio/wav", "audio_base64": blob,
    })
    url = r.json()["playback_url"]
    assert client.get(url).status_code == 200
    # Tampered path is rejected; missing signature is rejected.
    assert client.get(url.replace("neutral", "x").split("?")[0]).status_code == 403
    path = url.split("?")[0]
    assert client.get(path + "?expires=1&sig=abc").status_code == 403


def test_account_deletion_removes_data_and_stops_calls(user):
    client = user
    now = datetime.fromisoformat(client.get("/v1/dev/clock").json()["now_utc"])
    event = (now + timedelta(minutes=1)).isoformat()
    client.post("/v1/reminders", json={
        "title": "t", "event_time": event, "first_call_time": event,
    })
    r = client.delete("/v1/account")
    assert r.status_code == 200
    assert client.get("/v1/auth/me").status_code == 401
    # Nothing rings after deletion.
    # (login is impossible; use a fresh user to drive the clock)
    client.post("/v1/auth/register", json={
        "email": "next@example.com", "password": "some-long-password", "timezone": "UTC",
    })
    advance(client, 120)
    assert client.get("/v1/sim/incoming").json()["ringing"] is False


def test_rate_limit_on_login(client):
    for _ in range(10):
        client.post("/v1/auth/login", json={"email": "x@example.com", "password": "wrong-pass-123"})
    r = client.post("/v1/auth/login", json={"email": "x@example.com", "password": "wrong-pass-123"})
    assert r.status_code == 429


def test_password_minimum_length(client):
    r = client.post("/v1/auth/register", json={
        "email": "short@example.com", "password": "short", "timezone": "UTC",
    })
    assert r.status_code == 422

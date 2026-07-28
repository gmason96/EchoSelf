import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """A fresh app + fresh SQLite DB + fresh settings per test."""
    # CI's postgres job sets TEST_DATABASE_URL; default is per-test SQLite.
    db_url = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path}/test.db"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("ECHOSELF_ENV", "local")
    monkeypatch.setenv("MEDIA_DIR", str(tmp_path / "media"))
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-not-for-production")
    monkeypatch.setenv("RING_TIMEOUT_SECONDS", "45")

    from echoself.config import reset_settings_cache
    from echoself.db import reset_engine
    from echoself.providers.registry import reset_provider_cache
    from echoself.security import rate_limiter

    reset_settings_cache()
    reset_engine()
    reset_provider_cache()
    rate_limiter.reset()

    if os.environ.get("TEST_DATABASE_URL"):
        # Shared database (CI postgres job): start each test from a clean schema.
        from echoself import models
        from echoself.db import get_engine

        models.Base.metadata.drop_all(get_engine())

    from fastapi.testclient import TestClient

    from echoself.api.app import create_app

    app = create_app(with_worker=False)
    with TestClient(app) as tc:
        yield tc

    reset_engine()
    reset_settings_cache()
    reset_provider_cache()


@pytest.fixture()
def user(client):
    """A registered user with a verified, consented phone number."""
    r = client.post("/v1/auth/register", json={
        "email": "farris@example.com", "password": "correct-horse-battery",
        "name": "Farris", "timezone": "America/New_York",
    })
    assert r.status_code == 200, r.text
    r = client.post("/v1/phone/start-verification", json={"e164": "+15551230001"})
    assert r.status_code == 200, r.text
    code = r.json()["debug_code"]
    r = client.post("/v1/phone/confirm-verification",
                    json={"code": code, "consent_to_calls": True})
    assert r.status_code == 200, r.text
    return client


def tick(client):
    return client.post("/v1/dev/tick").json()["dispositions"]


def advance(client, seconds):
    r = client.post("/v1/dev/clock/advance", json={"seconds": seconds})
    assert r.status_code == 200, r.text
    return r.json()

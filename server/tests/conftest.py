"""Test harness: real Postgres, real migrations, fake providers.

A dedicated `continuity_test` database is created and migrated to head once
per run; every test starts with truncated tables (sweep-GUC set so append-only
triggers permit the wipe). The API is exercised through FastAPI's TestClient —
the same ASGI app production runs."""

from __future__ import annotations

import os
import pathlib
import subprocess
import tempfile

_TMP = tempfile.mkdtemp(prefix="continuity-objstore-")
os.environ.setdefault("CONTINUITY_ENV", "test")

# The database port is a machine fact, not a constant: dev machines run other
# projects, and a hardcoded 5432 will happily point the suite at somebody
# else's Postgres. One source of truth, overridable per machine.
DB_PORT = os.environ.get("CONTINUITY_DB_PORT", "5432")
DB_HOST = os.environ.get("CONTINUITY_DB_HOST", "127.0.0.1")
os.environ.setdefault(
    "CONTINUITY_DATABASE_URL",
    f"postgresql+psycopg://continuity_app:app@{DB_HOST}:{DB_PORT}/continuity_test")
os.environ.setdefault(
    "CONTINUITY_ADMIN_DATABASE_URL",
    f"postgresql+psycopg://continuity:continuity@{DB_HOST}:{DB_PORT}/continuity_test")
os.environ.setdefault("CONTINUITY_OBJECT_STORE_DIR", _TMP)
os.environ.setdefault("CONTINUITY_SECRET_KEY", "test-secret-key-not-for-prod")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from continuity.db import admin_engine, system_session  # noqa: E402
from continuity.models import Staff  # noqa: E402
from continuity.providers import registry  # noqa: E402
from continuity.services.auth import hash_password  # noqa: E402

SERVER_DIR = pathlib.Path(__file__).resolve().parents[1]


def _ensure_test_db() -> None:
    import psycopg

    with psycopg.connect(
            f"postgresql://continuity:continuity@{DB_HOST}:{DB_PORT}/postgres",
            autocommit=True) as conn:
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname='continuity_test'").fetchone()
        if not exists:
            conn.execute("CREATE DATABASE continuity_test")
    subprocess.run(["alembic", "upgrade", "head"], cwd=SERVER_DIR, check=True,
                   env={**os.environ}, capture_output=True)


_ensure_test_db()

TENANTED = [
    "audit_log", "deletion_requests", "memorial_records", "artifacts", "stories",
    "redactions", "transcripts", "recordings", "consent_events", "calls",
    "reminders", "interview_transitions", "interviews", "share_grants",
    "custody_subscriptions", "refunds", "orders", "magic_links", "people", "families",
]
GLOBAL = ["webhook_events", "funnel_events", "staff"]


@pytest.fixture(autouse=True)
def clean_db():
    with admin_engine().connect() as conn:
        conn.execute(text("SELECT set_config('app.deletion_sweep', 'on', false)"))
        for t in TENANTED + GLOBAL:
            conn.execute(text(f"DELETE FROM {t}"))
        conn.commit()
    registry.reset()
    from continuity.api.ratelimit import reset_limits
    reset_limits()
    yield


@pytest.fixture
def client():
    from continuity.api.app import app
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c


@pytest.fixture
def fake_payments():
    return registry.payments()


@pytest.fixture
def fake_notify():
    return registry.notify()


@pytest.fixture
def staff_client():
    """A SEPARATE TestClient (own cookie jar) logged in as staff — sharing a
    jar with the buyer client would silently swap principals mid-test."""
    from continuity.api.app import app
    with system_session() as db:
        db.add(Staff(email="ops@continuityapp.com", display_name="Ops",
                     password_hash=hash_password("operator-passphrase")))
    with TestClient(app, raise_server_exceptions=True) as c:
        r = c.post("/api/auth/staff/login",
                   json={"email": "ops@continuityapp.com",
                         "password": "operator-passphrase"})
        assert r.status_code == 204, r.text
        yield c


def buy_and_intake(client, fake_payments, *, email="susan@example.com",
                   name="Susan Miller", parent_name="Dorothy Miller",
                   parent_phone="+15555550100", tz="America/Chicago"):
    """Drive the REAL golden path: checkout → signed webhook → intake link →
    session cookie → intake. Returns (family_id, storyteller_id)."""
    r = client.post("/api/public/checkout", json={"email": email, "name": name})
    assert r.status_code == 200, r.text
    cs_id = r.json()["checkout_url"].rsplit("/", 1)[-1]
    payload = fake_payments.completed_event(cs_id, email=email)
    r = client.post("/api/public/stripe/webhook", content=payload,
                    headers={"stripe-signature": fake_payments.sign(payload)})
    assert r.status_code == 200, r.text
    token = _last_link_token(registry.notify())
    r = client.post("/api/auth/redeem", json={"token": token})
    assert r.status_code == 200, r.text
    family_id = r.json()["family_id"]
    r = client.post("/api/family/intake", json={
        "name": parent_name, "preferred_name": parent_name.split()[0],
        "phone": parent_phone, "timezone": tz,
        "hearing_notes": "wears one hearing aid",
        "topics_avoid": "her late sister June",
        "wish_asked": "How she and Dad met; the bakery years; the move west",
    })
    assert r.status_code == 201, r.text
    return family_id, r.json()["id"]


def _last_link_token(fake_notify) -> str:
    for msg in reversed(fake_notify.sent):
        if "token=" in msg.body:
            return msg.body.split("token=")[1].split()[0].strip()
    raise AssertionError("no magic link in outbox")

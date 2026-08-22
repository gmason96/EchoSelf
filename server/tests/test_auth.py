from datetime import UTC

import pytest

from continuity.db import system_session
from continuity.models import Family, Person
from continuity.providers import registry
from continuity.services.auth import issue_magic_link

pytestmark = pytest.mark.commerce  # auth ships with M3; no separate marker


def _person(email="known@example.com"):
    with system_session() as db:
        fam = Family(name="The Known family")
        db.add(fam)
        db.flush()
        p = Person(family_id=fam.id, role="buyer", display_name="Known", email=email)
        db.add(p)
        db.flush()
        db.expunge(p)
        return p


def test_request_link_never_enumerates(client):
    _person()
    assert client.post("/api/auth/request-link",
                       json={"email": "known@example.com"}).status_code == 204
    assert client.post("/api/auth/request-link",
                       json={"email": "stranger@example.com"}).status_code == 204
    sent = registry.notify().sent
    assert len(sent) == 1 and sent[0].to == "known@example.com"


def test_magic_link_is_single_use(client):
    p = _person()
    with system_session() as db:
        token = issue_magic_link(db, person=db.get(Person, p.id), purpose="archive")
    assert client.post("/api/auth/redeem", json={"token": token}).status_code == 200
    assert client.post("/api/auth/redeem", json={"token": token}).status_code == 401


def test_expired_link_rejected(client):
    from datetime import datetime, timedelta

    from sqlalchemy import update

    from continuity.models import MagicLink
    p = _person()
    with system_session() as db:
        token = issue_magic_link(db, person=db.get(Person, p.id), purpose="archive")
        db.execute(update(MagicLink).values(
            expires_at=datetime.now(UTC) - timedelta(minutes=1)))
    assert client.post("/api/auth/redeem", json={"token": token}).status_code == 401


def test_unknown_token_rejected(client):
    assert client.post("/api/auth/redeem",
                       json={"token": "x" * 43}).status_code == 401


def test_staff_login_wrong_password(client, staff_client):
    r = client.post("/api/auth/staff/login",
                    json={"email": "ops@continuityapp.com", "password": "wrong-password"})
    assert r.status_code == 401


def test_auth_rate_limit_engages(client):
    got_429 = False
    for _ in range(12):
        r = client.post("/api/auth/request-link", json={"email": "x@y.co"})
        if r.status_code == 429:
            got_429 = True
            break
    assert got_429, "auth rate limit never engaged"

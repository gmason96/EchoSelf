"""Cross-tenant access must be IMPOSSIBLE, not just unlikely. Proven at three
layers: API (cookie scoping), service (hostile family id), database (RLS)."""

import uuid

import pytest
from sqlalchemy import select, text

from continuity.db import tenant_session
from continuity.models import Person
from tests.conftest import buy_and_intake

pytestmark = pytest.mark.tenancy


def _two_families(client, fake_payments):
    fam_a, _ = buy_and_intake(client, fake_payments, email="susan@a.co",
                              name="Susan Alpha", parent_name="Dorothy Alpha")
    cookie_a = client.cookies.get("continuity_session")
    client.cookies.clear()
    fam_b, _ = buy_and_intake(client, fake_payments, email="ben@b.co",
                              name="Ben Beta", parent_name="Walter Beta")
    cookie_b = client.cookies.get("continuity_session")
    return fam_a, cookie_a, fam_b, cookie_b


def test_api_overview_is_scoped_to_own_family(client, fake_payments):
    fam_a, cookie_a, fam_b, cookie_b = _two_families(client, fake_payments)
    client.cookies.set("continuity_session", cookie_a)
    data = client.get("/api/family/overview").json()
    assert data["family_id"] == fam_a
    names = {p["display_name"] for p in data["people"]}
    assert "Dorothy Alpha" in names and "Walter Beta" not in names
    client.cookies.set("continuity_session", cookie_b)
    data = client.get("/api/family/overview").json()
    assert data["family_id"] == fam_b
    assert not {"Susan Alpha", "Dorothy Alpha"} & {p["display_name"]
                                                   for p in data["people"]}


def test_rls_blocks_hostile_family_id_even_in_service_code(client, fake_payments):
    """Simulates a buggy service that queries with the WRONG family scope:
    the database returns nothing rather than trusting the code."""
    fam_a, _, fam_b, _ = _two_families(client, fake_payments)
    with tenant_session(fam_a) as db:
        rows = db.execute(select(Person)).scalars().all()
        assert all(str(p.family_id) == fam_a for p in rows)
        # try to read B's people by explicit id — RLS filters them out
        b_people = db.execute(select(Person).where(
            Person.family_id == uuid.UUID(fam_b))).scalars().all()
        assert b_people == []
        # try to WRITE into B — RLS refuses the row
        db.add(Person(family_id=uuid.UUID(fam_b), role="family",
                      display_name="Intruder"))
        with pytest.raises(Exception, match="row-level security"):
            db.flush()
        db.rollback()


def test_unscoped_session_sees_nothing(client, fake_payments):
    buy_and_intake(client, fake_payments)
    with tenant_session(None) as db:
        assert db.execute(text("SELECT count(*) FROM people")).scalar() == 0


def test_tampered_cookie_rejected(client, fake_payments):
    buy_and_intake(client, fake_payments)
    good = client.cookies.get("continuity_session")
    client.cookies.set("continuity_session", good[:-4] + "AAAA")
    assert client.get("/api/family/overview").status_code == 401


def test_person_session_cannot_use_staff_surface(client, fake_payments):
    buy_and_intake(client, fake_payments)
    r = client.post("/api/admin/refunds",
                    json={"order_id": str(uuid.uuid4()), "reason": "buyer trying"})
    assert r.status_code == 403


def test_tenant_tables_list_is_complete():
    """The RLS migration + deletion sweep iterate TENANT_TABLES; a new table
    with family_id that isn't listed would silently skip both. Refuse that."""
    from continuity.models import TENANT_TABLES, Base
    with_family = {t.name for t in Base.metadata.tables.values()
                   if "family_id" in t.columns and t.name != "families"}
    assert with_family == set(TENANT_TABLES)


def test_sweep_order_covers_every_tenant_table():
    from continuity.models import SWEEP_ORDER, TENANT_TABLES
    assert set(SWEEP_ORDER) == set(TENANT_TABLES)


def test_prod_app_has_no_test_routes(monkeypatch):
    from continuity.config import settings
    monkeypatch.setenv("CONTINUITY_ENV", "prod")
    settings.cache_clear()
    try:
        from continuity.api.app import create_app
        schema = create_app().openapi()
        assert not any(p.startswith("/api/test") for p in schema["paths"])
    finally:
        monkeypatch.setenv("CONTINUITY_ENV", "test")
        settings.cache_clear()

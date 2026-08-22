"""M6: the sacred surface (memorial) and the kept promise (deletion)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text

from continuity.db import admin_engine, system_session
from continuity.models import TENANT_TABLES, DeletionRequest, Family, Person
from continuity.providers.registry import objectstore
from continuity.services import deletion as deletion_svc
from tests.conftest import buy_and_intake
from tests.test_archive import _family_member_client, completed_session

bereavement = pytest.mark.bereavement
deletion_m = pytest.mark.deletion


@bereavement
def test_declare_memorial_sets_state_and_custodian(client, fake_payments):
    fam, _ = buy_and_intake(client, fake_payments)
    r = client.post("/api/family/memorial", json={})
    assert r.status_code == 201
    custodian = r.json()["custodian_id"]
    with system_session() as db:
        family = db.get(Family, uuid.UUID(fam))
        assert family.status == "memorial" and family.memorialized_at is not None
        buyer = db.execute(select(Person).where(
            Person.family_id == uuid.UUID(fam),
            Person.role == "buyer")).scalar_one()
        assert custodian == str(buyer.id)  # declarer defaults to custodian
    assert client.get("/api/family/overview").json()["family_status"] == "memorial"


@bereavement
def test_memorial_archive_stays_fully_accessible(client, fake_payments,
                                                 staff_client):
    _fam, _iid, story_ids = completed_session(client, fake_payments, staff_client)
    client.post("/api/family/memorial", json={})
    assert client.get("/api/family/stories").status_code == 200
    assert client.get(f"/api/family/stories/{story_ids[0]}/audio").status_code == 200
    assert client.post("/api/family/export").status_code == 200  # never paywalled


@bereavement
def test_storyteller_cannot_be_custodian(client, fake_payments):
    _fam, storyteller_id = buy_and_intake(client, fake_payments)
    r = client.post("/api/family/memorial",
                    json={"custodian_person_id": storyteller_id})
    assert r.status_code == 409
    assert "living family member" in r.json()["detail"]


@bereavement
def test_memorial_deletion_locked_to_custodian(client, fake_payments,
                                               staff_client):
    fam, _iid, _sids = completed_session(client, fake_payments, staff_client)
    member = _family_member_client(fam, "full")
    client.post("/api/family/memorial", json={})  # buyer = custodian
    r = member.post("/api/family/deletion")
    assert r.status_code == 403
    assert "custodian" in r.json()["detail"]
    assert client.post("/api/family/deletion").status_code == 201  # custodian may


@bereavement
def test_custody_transfer_only_by_current_custodian(client, fake_payments,
                                                    staff_client):
    fam, _iid, _sids = completed_session(client, fake_payments, staff_client)
    member = _family_member_client(fam, "full")
    client.post("/api/family/memorial", json={})
    with system_session() as db:
        member_id = str(db.execute(select(Person).where(
            Person.role == "family")).scalar_one().id)
    assert member.post("/api/family/memorial/custody",
                       json={"new_custodian_id": member_id}).status_code == 403
    r = client.post("/api/family/memorial/custody",
                    json={"new_custodian_id": member_id})
    assert r.status_code == 200 and r.json()["custodian_id"] == member_id


@deletion_m
def test_deletion_has_undo_window_and_cancel(client, fake_payments):
    fam, _ = buy_and_intake(client, fake_payments)
    r = client.post("/api/family/deletion")
    assert r.status_code == 201
    body = r.json()
    execute_after = datetime.fromisoformat(body["execute_after"])
    assert execute_after - datetime.now(UTC) > timedelta(days=6, hours=23)
    with system_session() as db:
        req_id = uuid.UUID(body["request_id"])
        with pytest.raises(deletion_svc.DeletionError, match="undo window"):
            deletion_svc.execute_deletion(req_id)
    assert client.post("/api/family/deletion/cancel").status_code == 204
    with system_session() as db:
        assert db.get(Family, uuid.UUID(fam)).status == "active"


@deletion_m
def test_executed_sweep_leaves_zero_tenant_rows_and_empty_store(client,
                                                                fake_payments,
                                                                staff_client):
    fam, _iid, _sids = completed_session(client, fake_payments, staff_client)
    assert objectstore().list_prefix(f"families/{fam}") != []  # audio exists
    r = client.post("/api/family/deletion")
    req_id = uuid.UUID(r.json()["request_id"])
    report = deletion_svc.execute_deletion(
        req_id, now=datetime.now(UTC) + timedelta(days=8))

    assert report["_objects_removed"] > 0
    assert objectstore().list_prefix(f"families/{fam}") == []
    with admin_engine().connect() as conn:
        for table in TENANT_TABLES:
            if table == "deletion_requests":
                continue
            left = conn.execute(text(
                f"SELECT count(*) FROM {table} WHERE family_id = :fid"),
                {"fid": fam}).scalar()
            assert left == 0, f"{table} kept {left} rows"
    with system_session() as db:
        family = db.get(Family, uuid.UUID(fam))
        assert family.status == "deleted" and family.name == "deleted family"
        receipt = db.execute(select(DeletionRequest)).scalars().one()
        assert receipt.executed_at is not None
        assert receipt.sweep_report["recordings"] >= 1  # the receipt shows work

    # And the family's session is dead: overview now 404/401s.
    assert client.get("/api/family/overview").status_code in (401, 404)


@deletion_m
def test_double_execution_is_refused(client, fake_payments):
    _fam, _ = buy_and_intake(client, fake_payments)
    r = client.post("/api/family/deletion")
    req_id = uuid.UUID(r.json()["request_id"])
    deletion_svc.execute_deletion(req_id, now=datetime.now(UTC) + timedelta(days=8))
    with pytest.raises(deletion_svc.DeletionError, match="no pending request"):
        deletion_svc.execute_deletion(req_id,
                                      now=datetime.now(UTC) + timedelta(days=8))

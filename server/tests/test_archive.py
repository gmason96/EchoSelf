"""M6: export completeness, sharing scopes, audit-on-listen."""

import io
import json
import uuid
import zipfile
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from continuity.db import system_session, tenant_session
from continuity.models import AuditLog, Interview, Story
from continuity.services import callflow, pipeline
from continuity.services.auth import issue_magic_link
from continuity.sim import personas
from tests.conftest import buy_and_intake

pytestmark = pytest.mark.archive


def completed_session(client, fake_payments, staff_client, publish=True):
    """Golden path through call + pipeline + staff publication."""
    fam, _ = buy_and_intake(client, fake_payments)
    iid = next(i["id"] for i in client.get("/api/family/overview").json()["interviews"]
               if i["n"] == 1)
    client.post(f"/api/family/interviews/{iid}/handoff-sent")
    client.post(f"/api/family/interviews/{iid}/handoff-confirmed")
    local = (datetime.now(UTC) + timedelta(days=2)).astimezone(
        ZoneInfo("America/Chicago"))
    client.post(f"/api/family/interviews/{iid}/schedule",
                json={"date": local.strftime("%Y-%m-%d"), "time": "10:00"})
    with tenant_session(fam) as db:
        iv = db.get(Interview, uuid.UUID(iid))
        call = callflow.run_simulated_call(db, iv, personas.NervousDorothy())
        from continuity.models import Recording
        rec = db.execute(select(Recording).where(
            Recording.call_id == call.id)).scalar_one()
        pipeline.process_recording(db, rec.id)
        story_ids = [str(s.id) for s in db.execute(select(Story)).scalars()]
    if publish:
        for sid in story_ids:
            r = staff_client.post(f"/api/admin/stories/{sid}/publish",
                                  json={"approve": True})
            assert r.status_code == 200
    return fam, iid, story_ids


def test_export_bundle_is_complete_and_ordinary_formats(client, fake_payments,
                                                        staff_client):
    completed_session(client, fake_payments, staff_client)
    r = client.post("/api/family/export")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = set(z.namelist())
    assert {"session-1/recording.wav", "session-1/transcript.json",
            "session-1/transcript.md", "session-1/consent.json",
            "stories.json", "family.json", "MANIFEST.json", "README.txt"} <= names
    assert z.read("session-1/recording.wav")[:4] == b"RIFF"  # ordinary WAV
    consent = json.loads(z.read("session-1/consent.json"))
    assert any(c["kind"] == "granted" for c in consent)  # provenance travels
    stories = json.loads(z.read("stories.json"))
    assert len(stories) >= 2
    assert "No Continuity software is needed" in z.read("README.txt").decode()


def test_stories_visible_only_when_published(client, fake_payments, staff_client):
    completed_session(client, fake_payments, staff_client, publish=False)
    assert client.get("/api/family/stories").json()["stories"] == []


def _family_member_client(fam, scope):
    """Grant a share at `scope`, sign the member in via magic link."""
    from continuity.api.app import app
    from continuity.models import Person
    with system_session() as db:
        buyer = db.execute(select(Person).where(
            Person.family_id == uuid.UUID(fam),
            Person.role == "buyer")).scalar_one()
        from continuity.services import archive as archive_svc
        grant = archive_svc.grant_share(db, granted_by=buyer, name="Cousin Rita",
                                        email="rita@example.com", scope=scope)
        member = db.get(Person, grant.person_id)
        token = issue_magic_link(db, person=member, purpose="archive")
    c = TestClient(app)
    assert c.post("/api/auth/redeem", json={"token": token}).status_code == 200
    return c


def test_share_scope_matrix_enforced(client, fake_payments, staff_client):
    fam, _iid, story_ids = completed_session(client, fake_payments, staff_client)
    listener = _family_member_client(fam, "listen")
    sid = story_ids[0]
    assert listener.get("/api/family/stories").status_code == 200
    assert listener.get(f"/api/family/stories/{sid}/audio").status_code == 200
    assert listener.get(f"/api/family/stories/{sid}/transcript").status_code == 403
    assert listener.post("/api/family/export").status_code == 403

    reader = _family_member_client(fam, "read")
    assert reader.get(f"/api/family/stories/{sid}/transcript").status_code == 200
    assert reader.post("/api/family/export").status_code == 403

    full = _family_member_client(fam, "full")
    assert full.post("/api/family/export").status_code == 200


def test_revoked_grant_loses_access(client, fake_payments, staff_client):
    fam, _iid, _story_ids = completed_session(client, fake_payments, staff_client)
    member = _family_member_client(fam, "read")
    grant_id = None
    with system_session() as db:
        from continuity.models import ShareGrant
        grant_id = str(db.execute(select(ShareGrant)).scalars().one().id)
    assert client.post(f"/api/family/share/{grant_id}/revoke").status_code == 204
    assert member.get("/api/family/stories").status_code == 403


def test_every_listen_is_audited_and_family_visible(client, fake_payments,
                                                    staff_client):
    fam, _iid, story_ids = completed_session(client, fake_payments, staff_client)
    sid = story_ids[0]
    assert client.get(f"/api/family/stories/{sid}/audio").status_code == 200
    with system_session() as db:
        listens = db.execute(select(AuditLog).where(
            AuditLog.action == "recording.listen")).scalars().all()
        assert len(listens) == 1
        assert str(listens[0].family_id) == fam
    view = client.get("/api/family/audit").json()
    assert any(row["action"] == "recording.listen" for row in view)


def test_export_rate_limited_against_scraping(client, fake_payments, staff_client):
    completed_session(client, fake_payments, staff_client)
    codes = [client.post("/api/family/export").status_code for _ in range(8)]
    assert 429 in codes  # free forever ≠ hammerable (M1 ADVERSARY requirement)
    assert codes[0] == 200

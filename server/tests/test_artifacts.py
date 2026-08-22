"""M6: 24h artifacts behind the QA gate — nothing reaches a family unreviewed."""

import uuid

import pytest
from sqlalchemy import select

from continuity.db import system_session
from continuity.models import Artifact
from continuity.providers import registry
from continuity.providers.registry import objectstore
from tests.test_archive import completed_session

pytestmark = pytest.mark.artifacts


def _generate(client, fake_payments, staff_client):
    _fam, iid, _sids = completed_session(client, fake_payments, staff_client)
    r = staff_client.post("/api/admin/artifacts/generate",
                          json={"interview_id": iid})
    assert r.status_code == 201, r.text
    return {a["kind"]: a["artifact_id"] for a in r.json()}


def test_generation_yields_clip_and_excerpt_pending_qa(client, fake_payments,
                                                       staff_client):
    arts = _generate(client, fake_payments, staff_client)
    assert set(arts) == {"highlight_clip", "excerpt_page"}
    with system_session() as db:
        rows = db.execute(select(Artifact)).scalars().all()
        assert all(a.status == "qa_pending" for a in rows)
        clip = next(a for a in rows if a.kind == "highlight_clip")
        audio = objectstore().get(clip.object_key)
        assert audio[:4] == b"RIFF" and len(audio) > 1000  # a real cut clip
        excerpt = next(a for a in rows if a.kind == "excerpt_page")
        md = objectstore().get(excerpt.object_key).decode()
        assert md.startswith("# ") and "Session 1" in md
        assert "june" not in md.lower()  # redactions hold in artifacts too


def test_unreviewed_artifact_cannot_be_delivered(client, fake_payments,
                                                 staff_client):
    arts = _generate(client, fake_payments, staff_client)
    r = staff_client.post(f"/api/admin/artifacts/{arts['highlight_clip']}/deliver")
    assert r.status_code == 409
    assert "approved" in r.json()["detail"]


def test_qa_approve_then_deliver_notifies_buyer_asking_nothing(client,
                                                               fake_payments,
                                                               staff_client):
    arts = _generate(client, fake_payments, staff_client)
    aid = arts["highlight_clip"]
    assert staff_client.post(f"/api/admin/artifacts/{aid}/qa",
                             json={"approve": True}).json()["status"] == "approved"
    before = len(registry.notify().sent)
    assert staff_client.post(f"/api/admin/artifacts/{aid}/deliver"
                             ).json()["status"] == "delivered"
    sent = registry.notify().sent[before:]
    assert len(sent) == 1 and sent[0].template == "artifact_delivery"
    body = sent[0].body.lower()
    assert "?" not in body  # the delivery email asks for NOTHING


def test_qa_reject_blocks_delivery_forever(client, fake_payments, staff_client):
    arts = _generate(client, fake_payments, staff_client)
    aid = arts["excerpt_page"]
    staff_client.post(f"/api/admin/artifacts/{aid}/qa", json={"approve": False})
    assert staff_client.post(f"/api/admin/artifacts/{aid}/deliver"
                             ).status_code == 409
    # and it can't be re-QA'd back to life without a fresh generation
    assert staff_client.post(f"/api/admin/artifacts/{aid}/qa",
                             json={"approve": True}).status_code == 409


def test_generate_requires_pipeline_output(client, fake_payments, staff_client):
    from tests.conftest import buy_and_intake
    buy_and_intake(client, fake_payments)
    fake_iid = str(uuid.uuid4())
    r = staff_client.post("/api/admin/artifacts/generate",
                          json={"interview_id": fake_iid})
    assert r.status_code == 404

"""M7: the ops console tells the operator the truth, staff-only."""

import pytest

from tests.test_archive import completed_session

pytestmark = pytest.mark.trust


def test_console_is_staff_only(client, fake_payments):
    from tests.conftest import buy_and_intake
    buy_and_intake(client, fake_payments)  # buyer session, not staff
    for path in ("/api/admin/scorecard", "/api/admin/qa-queues",
                 "/api/admin/consent-audit", "/api/admin/audit-log"):
        assert client.get(path).status_code == 403, path


def test_scorecard_math_and_gates(client, fake_payments, staff_client):
    completed_session(client, fake_payments, staff_client)
    s = staff_client.get("/api/admin/scorecard").json()
    assert s["purchases"] == 1
    assert s["families_intaken"] == 1
    assert s["session1_completed"] == 1
    assert s["session1_completion_rate"] == 1.0
    assert s["families_reached_session2"] == 0
    assert s["gates"] == {"g1_demand": False,   # 1 < 5 — no rounding up
                          "g2_completion": True,
                          "g3_momentum": False}


def test_qa_queues_show_pending_work_and_flags(client, fake_payments,
                                               staff_client):
    _fam, iid, _sids = completed_session(client, fake_payments, staff_client,
                                         publish=False)
    staff_client.post("/api/admin/artifacts/generate", json={"interview_id": iid})
    q = staff_client.get("/api/admin/qa-queues").json()
    assert len(q["transcripts"]) == 1 and q["transcripts"][0]["status"] == "qa_pending"
    assert len(q["stories"]) >= 2
    assert {a["kind"] for a in q["artifacts"]} == {"highlight_clip", "excerpt_page"}
    # Dorothy's call had no flags; nothing demands a human
    assert q["flagged_calls"] == []


def test_flagged_calls_surface_robot_and_quality(client, fake_payments,
                                                 staff_client):
    import uuid as _uuid

    from continuity.db import tenant_session
    from continuity.models import Interview
    from continuity.services import callflow
    from continuity.sim import personas
    from tests.test_callsim import _scheduled_interview
    fam, iid = _scheduled_interview(client, fake_payments)
    with tenant_session(fam) as db:
        callflow.run_simulated_call(db, db.get(Interview, iid),
                                    personas.RobotSkeptic())
    q = staff_client.get("/api/admin/qa-queues").json()
    assert len(q["flagged_calls"]) == 1
    assert q["flagged_calls"][0]["robot_suspicion"] is True
    assert _uuid.UUID(q["flagged_calls"][0]["id"])  # a real, addressable call


def test_consent_ledger_shows_her_exact_yes(client, fake_payments, staff_client):
    completed_session(client, fake_payments, staff_client)
    rows = staff_client.get("/api/admin/consent-audit").json()
    kinds = [r["kind"] for r in rows]
    assert "granted" in kinds and "revoke_segment" in kinds
    granted = next(r for r in rows if r["kind"] == "granted")
    assert "okay" in (granted["words"] or "").lower()  # her words, verbatim


def test_audit_log_query_filters_by_action(client, fake_payments, staff_client):
    _fam, _iid, sids = completed_session(client, fake_payments, staff_client)
    client.get(f"/api/family/stories/{sids[0]}/audio")
    rows = staff_client.get("/api/admin/audit-log",
                            params={"action": "recording.listen"}).json()
    assert len(rows) == 1 and rows[0]["actor_type"] == "person"
    everything = staff_client.get("/api/admin/audit-log").json()
    assert len(everything) > len(rows)

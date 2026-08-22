import json

import pytest
from sqlalchemy import select

from continuity.db import system_session
from continuity.domain import statemachine as sm
from continuity.domain.policies import refund_decision
from continuity.models import Interview, Order, WebhookEvent
from tests.conftest import buy_and_intake

pytestmark = pytest.mark.commerce


def test_golden_purchase_creates_family_order_and_interviews(client, fake_payments):
    _family_id, _ = buy_and_intake(client, fake_payments)
    r = client.get("/api/family/overview")
    assert r.status_code == 200
    data = r.json()
    assert data["order_status"] == "paid"
    assert [i["n"] for i in data["interviews"]] == [1, 2, 3, 4]
    assert all(i["state"] == "created" for i in data["interviews"])
    roles = {p["role"] for p in data["people"]}
    assert roles == {"buyer", "storyteller"}


def test_webhook_replay_is_idempotent(client, fake_payments):
    r = client.post("/api/public/checkout",
                    json={"email": "a@b.co", "name": "Ann Reyes"})
    cs_id = r.json()["checkout_url"].rsplit("/", 1)[-1]
    payload = fake_payments.completed_event(cs_id, email="a@b.co", event_id="evt_1")
    sig = fake_payments.sign(payload)
    assert client.post("/api/public/stripe/webhook", content=payload,
                       headers={"stripe-signature": sig}).json()["status"] == "processed"
    # exact replay → no double fulfillment
    assert client.post("/api/public/stripe/webhook", content=payload,
                       headers={"stripe-signature": sig}).status_code == 200
    with system_session() as db:
        orders = db.execute(select(Order)).scalars().all()
        assert len(orders) == 1 and orders[0].status == "paid"
        assert db.execute(select(WebhookEvent)).scalars().one().stripe_event_id == "evt_1"


def test_divergent_replay_is_flagged_not_processed(client, fake_payments):
    r = client.post("/api/public/checkout",
                    json={"email": "a@b.co", "name": "Ann Reyes"})
    cs_id = r.json()["checkout_url"].rsplit("/", 1)[-1]
    p1 = fake_payments.completed_event(cs_id, email="a@b.co", event_id="evt_dup")
    client.post("/api/public/stripe/webhook", content=p1,
                headers={"stripe-signature": fake_payments.sign(p1)})
    tampered = json.loads(p1)
    tampered["data"]["object"]["amount_total"] = 1
    p2 = json.dumps(tampered).encode()
    client.post("/api/public/stripe/webhook", content=p2,
                headers={"stripe-signature": fake_payments.sign(p2)})
    with system_session() as db:
        ev = db.execute(select(WebhookEvent)).scalars().one()
        assert ev.status == "divergent_replay"
        assert db.execute(select(Order)).scalars().one().status == "paid"  # untouched


def test_bad_webhook_signature_rejected(client, fake_payments):
    payload = b'{"id": "evt_forged", "type": "checkout.session.completed"}'
    r = client.post("/api/public/stripe/webhook", content=payload,
                    headers={"stripe-signature": "deadbeef"})
    assert r.status_code == 400
    with system_session() as db:
        assert db.execute(select(WebhookEvent)).scalars().all() == []


def test_amount_mismatch_refuses_fulfillment(client, fake_payments):
    r = client.post("/api/public/checkout",
                    json={"email": "a@b.co", "name": "Ann Reyes"})
    cs_id = r.json()["checkout_url"].rsplit("/", 1)[-1]
    payload = json.loads(fake_payments.completed_event(cs_id, email="a@b.co"))
    payload["data"]["object"]["amount_total"] = 100  # $1 for a $149 product
    p = json.dumps(payload).encode()
    r = client.post("/api/public/stripe/webhook", content=p,
                    headers={"stripe-signature": fake_payments.sign(p)})
    assert r.status_code == 422
    with system_session() as db:
        assert db.execute(select(Order)).scalars().one().status == "pending"


def test_refund_policy_unit_table():
    assert refund_decision(14900, 0).basis == "pre_session_2_full"
    assert refund_decision(14900, 0).amount_cents == 14900
    assert refund_decision(14900, 1).amount_cents == 14900
    d2 = refund_decision(14900, 2)
    assert d2.basis == "per_session" and d2.amount_cents == 7600  # 2x $38 rounded up
    assert refund_decision(14900, 3).amount_cents == 3800
    assert refund_decision(14900, 4).basis == "none"
    with pytest.raises(ValueError):
        refund_decision(0, 1)


def test_refund_flow_full_before_session_two(client, fake_payments, staff_client):
    buy_and_intake(client, fake_payments)
    with system_session() as db:
        order = db.execute(select(Order)).scalars().one()
        order_id = str(order.id)
    r = staff_client.post("/api/admin/refunds",
                          json={"order_id": order_id, "reason": "buyer request"})
    assert r.status_code == 201, r.text
    assert r.json() == {"refund_id": r.json()["refund_id"],
                        "amount_cents": 14900, "policy_basis": "pre_session_2_full"}
    with system_session() as db:
        assert db.execute(select(Order)).scalars().one().status == "refunded"
    # second refund attempt: nothing refundable
    assert staff_client.post("/api/admin/refunds",
                             json={"order_id": order_id, "reason": "again"}
                             ).status_code == 422


def test_refund_after_two_sessions_is_per_session(client, fake_payments, staff_client):
    buy_and_intake(client, fake_payments)
    with system_session() as db:
        order = db.execute(select(Order)).scalars().one()
        order_id = str(order.id)
        for iv in db.execute(select(Interview).where(Interview.n.in_([1, 2]))).scalars():
            iv.state = sm.COMPLETED  # fixture shortcut; transitions tested in M4
    r = staff_client.post("/api/admin/refunds",
                          json={"order_id": order_id, "reason": "moving on"})
    assert r.status_code == 201
    assert r.json()["amount_cents"] == 7600
    assert r.json()["policy_basis"] == "per_session"
    with system_session() as db:
        assert db.execute(select(Order)).scalars().one().status == "partially_refunded"


def test_no_pan_shaped_input_accepted(client):
    r = client.post("/api/public/checkout", json={
        "email": "a@b.co", "name": "Ann", "card_number": "4242424242424242"})
    assert r.status_code == 422  # extra fields forbidden: PCI stays Stripe's problem


def test_intake_requires_buyer_auth(client):
    r = client.post("/api/family/intake", json={"name": "X", "phone": "+155555501"})
    assert r.status_code == 401


def test_double_intake_conflicts(client, fake_payments):
    buy_and_intake(client, fake_payments)
    r = client.post("/api/family/intake", json={
        "name": "Second Parent", "phone": "+15555550199"})
    assert r.status_code == 409

"""Chaos drills (DoD `chaos`):
1. Kill Postgres MID-WRITE: hammer transactional two-table writes, stop the
   cluster with -m immediate under them, restart, verify NO partial state
   (every drill family has its person — atomicity held) and clean recovery.
2. Stripe replay storm: 100 exact replays + 20 divergent replays of one paid
   event → exactly one paid order, event flagged, nothing double-fulfilled.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time

sys.path.insert(0, ".")
from fastapi.testclient import TestClient
from sqlalchemy import text

import tests.conftest  # noqa: F401  (env + migrated test db)
from continuity.db import admin_engine, system_session
from continuity.models import Family, Person
from continuity.providers import registry


def drill_pg_kill() -> None:
    print("chaos: postgres kill mid-write")
    stop = threading.Event()
    attempted, committed, integrity_bad = [0], [0], [0]

    def writer() -> None:
        while not stop.is_set():
            attempted[0] += 1
            try:
                with system_session() as db:
                    fam = Family(name=f"chaos-{attempted[0]}")
                    db.add(fam)
                    db.flush()
                    db.add(Person(family_id=fam.id, role="buyer",
                                  display_name="Chaos Buyer"))
                committed[0] += 1
            except Exception:
                pass  # expected while the db is down
            time.sleep(0.01)

    t = threading.Thread(target=writer)
    t.start()
    time.sleep(1.0)
    subprocess.run(["pg_ctlcluster", "16", "main", "stop", "-m", "immediate"],
                   check=True, capture_output=True)
    time.sleep(1.5)
    subprocess.run(["pg_ctlcluster", "16", "main", "start"],
                   check=True, capture_output=True)
    time.sleep(2.0)
    stop.set()
    t.join()

    with admin_engine().connect() as conn:
        orphans = conn.execute(text(
            "SELECT count(*) FROM families f WHERE f.name LIKE 'chaos-%' "
            "AND NOT EXISTS (SELECT 1 FROM people p WHERE p.family_id = f.id)"
        )).scalar()
        integrity_bad[0] = orphans or 0
        conn.execute(text("SELECT set_config('app.deletion_sweep','on',false)"))
        conn.execute(text("DELETE FROM people WHERE display_name='Chaos Buyer'"))
        conn.execute(text("DELETE FROM families WHERE name LIKE 'chaos-%'"))
        conn.commit()
    print(f"  attempted={attempted[0]} committed={committed[0]} "
          f"orphaned_partials={integrity_bad[0]}")
    assert committed[0] > 0, "writer never succeeded — drill inconclusive"
    assert attempted[0] > committed[0], "db never actually went down — drill inconclusive"
    assert integrity_bad[0] == 0, "PARTIAL STATE FOUND — transactionality broken"
    print("  PASS: no partial writes; clean recovery")


def drill_stripe_replay_storm() -> None:
    print("chaos: stripe replay storm")
    from continuity.api.app import app
    registry.reset()
    client = TestClient(app)
    r = client.post("/api/public/checkout",
                    json={"email": "storm@example.com", "name": "Storm Test"})
    cs_id = r.json()["checkout_url"].rsplit("/", 1)[-1]
    pay = registry.payments()
    payload = pay.completed_event(cs_id, email="storm@example.com",
                                  event_id="evt_storm")
    sig = pay.sign(payload)
    for _ in range(100):
        assert client.post("/api/public/stripe/webhook", content=payload,
                           headers={"stripe-signature": sig}).status_code == 200
    tampered = json.loads(payload)
    tampered["data"]["object"]["amount_total"] = 1
    p2 = json.dumps(tampered).encode()
    for _ in range(20):
        client.post("/api/public/stripe/webhook", content=p2,
                    headers={"stripe-signature": pay.sign(p2)})
    with system_session() as db:
        from sqlalchemy import select

        from continuity.models import Order, WebhookEvent
        orders = db.execute(select(Order).where(
            Order.stripe_checkout_id == cs_id)).scalars().all()
        assert len(orders) == 1 and orders[0].status == "paid", "double fulfillment!"
        ev = db.execute(select(WebhookEvent).where(
            WebhookEvent.stripe_event_id == "evt_storm")).scalar_one()
        assert ev.status == "divergent_replay"
    print("  PASS: 120 replays → 1 paid order, divergence flagged")


if __name__ == "__main__":
    drill_pg_kill()
    drill_stripe_replay_storm()
    print("CHAOS DRILLS PASS")

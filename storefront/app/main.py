"""Continuity storefront — the $149 test.

Serves the landing page, takes real money via Stripe Checkout (test mode
until the operator flips STRIPE_SECRET_KEY to a live key), collects the
post-purchase intake, and logs funnel events to Postgres.

No product code lives here. This is a cash register with a guest book.
"""

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

import psycopg
import stripe
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

log = logging.getLogger("continuity")
logging.basicConfig(level=logging.INFO)

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000")
DATABASE_URL = os.environ.get("DATABASE_URL", "")
CONTACT_EMAIL = os.environ.get("CONTACT_EMAIL", "")
stripe.api_key = os.environ.get("STRIPE_SECRET_KEY", "")

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
DATA_DIR = Path(__file__).resolve().parent.parent / "data"

PRICE_CENTS = 14900
PRODUCT_NAME = "Continuity — Four Guided Interviews"

app = FastAPI(title="Continuity storefront")

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id          BIGSERIAL PRIMARY KEY,
    ts          TIMESTAMPTZ NOT NULL DEFAULT now(),
    type        TEXT NOT NULL,          -- page_view | checkout_start | purchase | intake_submitted
    visitor_id  TEXT,
    path        TEXT,
    utm_source  TEXT,
    utm_medium  TEXT,
    utm_campaign TEXT,
    utm_content TEXT,
    meta        JSONB
);
CREATE TABLE IF NOT EXISTS purchases (
    id                 BIGSERIAL PRIMARY KEY,
    ts                 TIMESTAMPTZ NOT NULL DEFAULT now(),
    stripe_session_id  TEXT UNIQUE,
    email              TEXT,
    amount_cents       INTEGER,
    livemode           BOOLEAN NOT NULL DEFAULT FALSE,
    utm_source         TEXT,
    utm_campaign       TEXT
);
CREATE TABLE IF NOT EXISTS intakes (
    id                 BIGSERIAL PRIMARY KEY,
    ts                 TIMESTAMPTZ NOT NULL DEFAULT now(),
    stripe_session_id  TEXT,
    buyer_name         TEXT,
    buyer_email        TEXT,
    buyer_phone        TEXT,
    parent_name        TEXT,
    parent_phone       TEXT,
    parent_timezone    TEXT,
    relationship       TEXT,
    wish_asked         TEXT,            -- "3 things you wish you'd asked" (quiet product research)
    topics_avoid       TEXT,
    hearing_tech_notes TEXT,
    best_call_times    TEXT
);
-- Fulfillment log, written by the operator (see RUNBOOK.md). The scorecard
-- gates are computed from this table; it is the source of truth on completion.
CREATE TABLE IF NOT EXISTS sessions (
    id           BIGSERIAL PRIMARY KEY,
    intake_id    BIGINT REFERENCES intakes(id),
    n            INTEGER NOT NULL CHECK (n BETWEEN 1 AND 4),
    status       TEXT NOT NULL DEFAULT 'scheduled',  -- scheduled | completed | no_show | refunded
    scheduled_for TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    notes        TEXT,
    UNIQUE (intake_id, n)
);
"""


def db():
    return psycopg.connect(DATABASE_URL, autocommit=True)


def db_exec(sql: str, params=None):
    """Run a write; if the DB is down, spill to a local JSONL so no funnel
    data is silently lost during dev."""
    try:
        with db() as conn:
            conn.execute(sql, params or [])
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("db unavailable (%s); spilling to data/spill.jsonl", exc)
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(DATA_DIR / "spill.jsonl", "a") as fh:
            fh.write(json.dumps({
                "ts": datetime.now(timezone.utc).isoformat(),
                "sql": sql.strip().split("(")[0].strip(),
                "params": [str(p) for p in (params or [])],
            }) + "\n")
        return False


@app.on_event("startup")
def init_db():
    try:
        with db() as conn:
            conn.execute(SCHEMA)
        log.info("schema ready")
    except Exception as exc:  # noqa: BLE001
        log.warning("could not init db (%s) — page still serves, events spill locally", exc)


# ---------------------------------------------------------------- pages

@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/intake")
def intake_page():
    return FileResponse(STATIC_DIR / "intake.html")


# ---------------------------------------------------------------- api

@app.post("/api/event")
async def api_event(req: Request):
    body = await req.json()
    etype = str(body.get("type", ""))[:40]
    if etype not in {"page_view", "checkout_start", "intake_submitted", "faq_open"}:
        return JSONResponse({"ok": False}, status_code=400)
    utm = body.get("utm") or {}
    db_exec(
        """INSERT INTO events (type, visitor_id, path, utm_source, utm_medium,
                               utm_campaign, utm_content, meta)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
        [etype, str(body.get("visitor_id", ""))[:64], str(body.get("path", ""))[:200],
         str(utm.get("source", ""))[:80], str(utm.get("medium", ""))[:80],
         str(utm.get("campaign", ""))[:80], str(utm.get("content", ""))[:80],
         json.dumps(body.get("meta") or {})[:2000]],
    )
    return {"ok": True}


@app.post("/api/checkout")
async def api_checkout(req: Request):
    body = await req.json()
    utm = body.get("utm") or {}
    session = stripe.checkout.Session.create(
        mode="payment",
        line_items=[{
            "quantity": 1,
            "price_data": {
                "currency": "usd",
                "unit_amount": PRICE_CENTS,
                "product_data": {
                    "name": PRODUCT_NAME,
                    "description": ("Four guided phone conversations with your parent. "
                                    "Recordings, full transcript, private family archive. "
                                    "Scheduled within 48h; first call within 7 days; "
                                    "full refund any time before session 2."),
                },
            },
        }],
        success_url=f"{BASE_URL}/intake?cs={{CHECKOUT_SESSION_ID}}",
        cancel_url=f"{BASE_URL}/",
        metadata={
            "visitor_id": str(body.get("visitor_id", ""))[:64],
            "utm_source": str(utm.get("source", ""))[:80],
            "utm_campaign": str(utm.get("campaign", ""))[:80],
        },
    )
    return {"url": session.url}


@app.post("/api/stripe/webhook")
async def stripe_webhook(req: Request):
    payload = await req.body()
    sig = req.headers.get("stripe-signature", "")
    try:
        event = stripe.Webhook.construct_event(
            payload, sig, os.environ.get("STRIPE_WEBHOOK_SECRET", ""))
    except Exception:  # noqa: BLE001
        return JSONResponse({"ok": False}, status_code=400)
    if event["type"] == "checkout.session.completed":
        s = event["data"]["object"]
        md = s.get("metadata") or {}
        db_exec(
            """INSERT INTO purchases (stripe_session_id, email, amount_cents,
                                      livemode, utm_source, utm_campaign)
               VALUES (%s,%s,%s,%s,%s,%s)
               ON CONFLICT (stripe_session_id) DO NOTHING""",
            [s["id"], (s.get("customer_details") or {}).get("email"),
             s.get("amount_total"), bool(s.get("livemode")),
             md.get("utm_source"), md.get("utm_campaign")],
        )
        db_exec(
            "INSERT INTO events (type, visitor_id, meta) VALUES ('purchase', %s, %s)",
            [md.get("visitor_id", ""), json.dumps({"stripe_session_id": s["id"]})],
        )
    return {"ok": True}


@app.post("/api/intake")
async def api_intake(req: Request):
    b = await req.json()
    f = lambda k, n=500: str(b.get(k, "")).strip()[:n]  # noqa: E731
    db_exec(
        """INSERT INTO intakes (stripe_session_id, buyer_name, buyer_email, buyer_phone,
                                parent_name, parent_phone, parent_timezone, relationship,
                                wish_asked, topics_avoid, hearing_tech_notes, best_call_times)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        [f("cs", 120), f("buyer_name", 120), f("buyer_email", 200), f("buyer_phone", 40),
         f("parent_name", 120), f("parent_phone", 40), f("parent_timezone", 60),
         f("relationship", 60), f("wish_asked", 2000), f("topics_avoid", 1000),
         f("hearing_tech_notes", 1000), f("best_call_times", 300)],
    )
    db_exec("INSERT INTO events (type, visitor_id, meta) VALUES ('intake_submitted', %s, %s)",
            [f("visitor_id", 64), json.dumps({"cs": f("cs", 120)})])
    return {"ok": True}


@app.get("/api/scorecard")
def api_scorecard():
    """The gates from SCORECARD.md, computed live. Read-only."""
    try:
        with db() as conn:
            purchases = conn.execute(
                "SELECT count(*) FROM purchases").fetchone()[0]
            families = conn.execute("SELECT count(*) FROM intakes").fetchone()[0]
            s1_done = conn.execute(
                "SELECT count(DISTINCT intake_id) FROM sessions WHERE n=1 AND status='completed'"
            ).fetchone()[0]
            s2_done = conn.execute(
                "SELECT count(DISTINCT intake_id) FROM sessions WHERE n=2 AND status='completed'"
            ).fetchone()[0]
    except Exception as exc:  # noqa: BLE001
        return JSONResponse({"error": f"db unavailable: {exc}"}, status_code=503)
    s1_rate = (s1_done / families) if families else 0.0
    return {
        "purchases": purchases,
        "families_intaken": families,
        "session1_completed": s1_done,
        "session1_completion_rate": round(s1_rate, 3),
        "families_reached_session2": s2_done,
        "gate_purchases_ge_5": purchases >= 5,
        "gate_s1_completion_ge_60pct": families > 0 and s1_rate >= 0.60,
        "gate_s2_families_ge_3": s2_done >= 3,
        "note": "Yellow is red. All three gates must be true. See SCORECARD.md for windows.",
    }


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

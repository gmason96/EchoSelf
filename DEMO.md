# DEMO.md — the 3-minute demo, scripted

Prereqs (once): Postgres running (`infra/db_bootstrap.sql` applied,
`cd server && alembic upgrade head`), `pnpm install`.

```bash
# terminal 1 — API (test env: fake providers, sim telephony, test-only surface)
cd server && CONTINUITY_ENV=test \
  CONTINUITY_DATABASE_URL=postgresql+psycopg://continuity_app:app@127.0.0.1:5432/continuity_test \
  CONTINUITY_ADMIN_DATABASE_URL=postgresql+psycopg://continuity:continuity@127.0.0.1:5432/continuity_test \
  python3 -m uvicorn continuity.api.app:app --port 8000
# terminal 2 — web
cd apps/web && pnpm dev     # http://localhost:5173
```

**0:00 — The promise (landing).** Open `/`. Read the hero and the
plain-English promise list. Click **Give the interviews — $149** → name +
email → Continue. (Fake checkout: grab the `cs_…` id from the URL bar.)

**0:30 — Payment lands.** Simulate Stripe's webhook (or run the golden E2E,
which does all of this: `cd apps/web && pnpm exec playwright test e2e/golden.spec.ts --headed`):

```bash
cd server && python3 - <<'EOF'
import json, hmac, hashlib, httpx
cs = input("cs id: ").strip()
payload = json.dumps({"id": f"evt_demo_{cs}", "type": "checkout.session.completed",
  "livemode": False, "data": {"object": {"id": cs, "payment_intent": "pi_demo",
  "amount_total": 14900, "customer_details": {"email": "demo@example.com"},
  "metadata": {}}}}).encode()
sig = hmac.new(b"dev-only-secret-rotate-me", payload, hashlib.sha256).hexdigest()
print(httpx.post("http://localhost:8000/api/public/stripe/webhook", content=payload,
  headers={"stripe-signature": sig, "content-type": "application/json"}).json())
print(httpx.get("http://localhost:8000/api/test/outbox").json()[-1]["body"])
EOF
```

Open the printed `/welcome?token=…` link: **the promise renders before any
form asks for your mother's phone number.** Fill the intake (three things
you wish you'd asked → they get asked).

**1:15 — The handoff & the invitation.** On `/archive`: the warm-handoff
note is drafted in the buyer's voice, quoting their own intake. Mark it
sent → confirmed → pick a date. The next call renders as a letterpress
invitation: *"Tuesday morning, the 9th, at ten — their time."*

**1:45 — Four sessions, simulated.** For each interview id from
`GET /api/family/overview`:

```bash
curl -s -X POST localhost:8000/api/test/run-call \
  -H 'content-type: application/json' \
  -d '{"interview_id": "<id>", "persona": "dorothy"}'
```

Dorothy consents on tape, tells the icebox story, cries once about June,
says "don't put that in" — watch the pipeline honor it.

**2:15 — The operator's minute.** `/admin` (seed via
`POST /api/test/seed-staff`). The scorecard's first number is session-1
completion. Publish the stories; approve the highlight clip; Deliver.
Consent ledger shows Dorothy's exact yes, verbatim.

**2:45 — The heirloom.** Back on `/archive`: chapters, a story page that
plays when you click a paragraph, the consent badge, and — the part that is
the company — **June is not in the transcript and not in the audio.** Click
*Export everything* in the vow footer: a zip of ordinary WAV/JSON/Markdown,
consent record included, no paywall, ever.

**3:00.** The vow footer's other link is *Delete everything*. It works, it's
verified, and it leaves a receipt. That's the pitch.

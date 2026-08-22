# RUNBOOK.md — run the whole experiment without asking Claude anything

## 0. Preview locally
```bash
cp .env.example .env        # fill in Stripe TEST keys + CONTACT_EMAIL
docker compose up --build   # → http://localhost:8000
```
Stripe test webhook (separate terminal, optional but recommended):
`stripe listen --forward-to localhost:8000/api/stripe/webhook` → copy the
printed `whsec_...` into `.env`, restart. Test card: `4242 4242 4242 4242`.

## 1. Launch (each step gated on your own go/no-go)
1. Pick headline (V1/V2/V3 — comment block in `storefront/static/index.html`),
   set `CONTACT_EMAIL` there and in `.env`.
2. **Flip live:** replace `STRIPE_SECRET_KEY` + `STRIPE_WEBHOOK_SECRET` in
   `.env` with live-mode values. That's the whole switch.
3. **Deploy** — with backend (Stripe + DB + events all work): any small host
   running `docker compose up -d` behind HTTPS; set `BASE_URL` to the public
   URL. Static-only ($0 hosts; create a $149 Stripe **Payment Link** first and
   paste it into `CONFIG.STRIPE_PAYMENT_LINK` in `index.html`; funnel events
   won't be captured):
   `npx wrangler pages deploy storefront/static --project-name continuity`
   or `aws s3 sync storefront/static s3://YOUR-BUCKET --delete` (+ CloudFront).
4. Buy one order yourself end-to-end, refund it, mark it excluded.
5. Work `LAUNCH_KIT.md` §D checklist. Write Day-0 date into `SCORECARD.md`.

## 2. Per purchase → session 4 (the loop)
1. **Purchase arrives** (Stripe email / `purchases` table). Buyer lands on the
   intake form automatically.
2. **Within 48h:** send the buyer email (kit/SCHEDULING_TEMPLATES.md §1) with
   the warm-handoff note (§2). Confirm the parent got it before scheduling.
3. **Schedule session 1** (within 7 days of purchase). Log it:
   ```bash
   docker compose exec db psql -U continuity -c \
   "INSERT INTO sessions (intake_id, n, status, scheduled_for)
    VALUES (<intake_id>, 1, 'scheduled', '2026-09-02 15:00-05');"
   ```
   (Find intake ids: `SELECT id, parent_name FROM intakes;`)
4. **Day before:** buyer sends the reminder text (§3).
5. **The call:** prep sheet from INTERVIEWER_GUIDE.md · recording rig +
   consent script from kit/CALL_LOGISTICS.md · **book session n+1 before
   hanging up** · timestamp highlight moments live.
6. **Within 24h:** whisper transcript → cut highlight (kit/ARTIFACT_WORKFLOW.md)
   → send delivery email (§5) → S3 parity sync → update the row:
   ```bash
   ... "UPDATE sessions SET status='completed', completed_at=now()
        WHERE intake_id=<id> AND n=<n>;
        INSERT INTO sessions (intake_id, n, status, scheduled_for)
        VALUES (<id>, <n+1>, 'scheduled', '<agreed time>');"
   ```
   No-show → `status='no_show'` + protocol in §4. Refund → Stripe dashboard,
   set `status='refunded'`, log the reason verbatim in SCORECARD.md.
7. **After session 4:** full archive delivery + "what almost stopped you?"
   (§6) → answer into SCORECARD.md qualitative log.

## 3. Measure
- Anytime: `curl -s localhost:8000/api/scorecard` (or /api/scorecard on the
  deployed URL) — the three gates, live. SQL versions in SCORECARD.md.
- Every objection / no-pickup / "I'd buy if" → SCORECARD.md table, same day.
- **Day 28:** one reading. All three gates green → build mission. Anything
  else → SCORECARD.md "Outcomes" says exactly what happens; no negotiating.

## Standing promises (never break these to hit a number)
Consent on tape every call · full refund before session 2, cheerfully ·
recordings exportable + deletable, never training data, never sold ·
we'd rather refund than chase a reluctant parent.

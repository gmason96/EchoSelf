# EchoSelf Runbook

## Emergency: stop all outbound calls now

Set `ECHOSELF_KILL_SWITCH=true` on the worker (and api) and restart/redeploy.
Leased runs re-queue with a 5-minute deferral; nothing dials while the switch
is on. Turning it off resumes the queue — nothing is lost.

## A user reports unwanted calls

1. Look up the user; set `opted_out_all_calls=true` (Preferences PATCH or SQL).
   The scheduler cancels their runs at dispatch time.
2. Verify a `ConsentRecord(type=AUTOMATED_CALLS)` exists for them; if not,
   treat as an incident (consent gate failed) and pull audit events.
3. Remind them: saying "stop calling me" on any call does this automatically.

## Calls not going out

1. `GET /v1/health` on api; check worker logs for `worker tick failed`.
2. `GET /v1/metrics`: is `calls.scheduled` growing but not `calls.dispatched`?
3. Common dispositions in logs (`dispatch` lines):
   - `kill_switch` — switch is on
   - `quiet_hours_deferred` — expected behavior; check user's quiet hours
   - `phone_unverified` — user's phone lost verified/consent status
   - `daily_call_limit` — cost cap hit
   - `provider_error` + `retry_scheduled` — Twilio outage; backoff is automatic
4. Stuck rows: the reconciler re-queues expired leases and no-answers stuck
   rings every tick. If a worker died mid-lease, recovery is ≤ `LEASE_SECONDS`.

## Duplicate-call report

Should be impossible: unique idempotency key per (occurrence, attempt) plus
CAS leasing. Check `calls.duplicate_prevented` metric (that's the guard
working). If a real duplicate dialed, compare `provider_call_id`s and audit
events for the two runs and file a bug with both rows.

## Webhook signature failures (Twilio)

Log line `webhook signature rejected`. Almost always `PUBLIC_BASE_URL` not
exactly matching the external URL (scheme/host/port must match what Twilio
called). Fix the env var; do not disable verification.

## Provider outage playbooks

- **Twilio down**: dispatch fails → exponential backoff retries (1/2/4 min,
  max 3 attempts) → occurrence FAILED + in-app visibility. No action needed
  beyond monitoring; runs created during the outage dial when it clears.
- **ElevenLabs down**: enrollment completion returns 502 and the profile is
  marked FAILED (user can retry); calls fall back to the neutral voice.
- **OpenAI down**: conversation falls back to the deterministic local policy
  automatically (log: `openai turn failed; using local policy`).

## Database

- SQLite (dev): file `var/echoself.db` (WAL mode). Postgres (prod): RDS with
  7-day backups. Schema creation is idempotent: `make db-migrate`.

## Demo clock misbehaving (local only)

`POST /v1/dev/clock/reset` zeroes the offset. The clock is stored in
`app_state` and shared by api + worker; production ignores it entirely.

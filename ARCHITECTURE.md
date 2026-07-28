# EchoSelf Architecture

## Stack decision (documented assumption)

The original spec described a TypeScript monorepo. The project owner stated a
**Python backend preference**, so the system is a Python monolith organized as
packages that mirror the spec's monorepo layout:

| Spec package | This repo |
|---|---|
| `apps/api` | `echoself/api/` (FastAPI, REST + OpenAPI at `/api/docs`) |
| `apps/worker` | `echoself/worker/` (standalone or embedded loop) |
| `apps/web` | `web/` (no-build SPA served by the API; mobile-first) |
| `packages/contracts` | `echoself/api/schemas.py` (Pydantic) |
| `packages/database` | `echoself/models.py`, `echoself/db.py` (SQLAlchemy) |
| `packages/ai` | `echoself/domain/interpret.py`, `echoself/domain/calls.py`, `echoself/providers/openai_llm.py` |
| `packages/telephony` | `echoself/providers/twilio.py` + `sim.py` |
| `packages/voice` | `echoself/providers/elevenlabs.py` + `sim.py` |
| `packages/speech` | `echoself/providers/base.py::SpeechProvider` (+ sim) |
| `packages/scheduler` | `echoself/domain/scheduling.py` |
| `packages/config` | `echoself/config.py` (typed env) |
| `packages/observability` | `echoself/observability.py` |
| BullMQ | **database-backed job store** (see "Scheduling") |

Redis remains in the compose file for a future shared rate limiter; making the
scheduler DB-backed rather than queue-backed was a deliberate durability
choice: jobs *are* rows, so state and schedule can never disagree.

## Flow

```
User ── web SPA ── FastAPI /v1 ──┬─ PostgreSQL / SQLite
                                 ├─ Interpretation (LLMProvider: local parser | OpenAI)
                                 ├─ VoiceProvider (sim | ElevenLabs)
                                 └─ TelephonyProvider (sim | Twilio)
Worker loop ── lease due CallRuns ── validate (consent, quiet hours, budgets)
           ── dial via TelephonyProvider ── webhooks/sim events update state
Answered call ── conversation orchestrator (domain/calls.py)
           ── LLMProvider decides ── server validates & executes tools
           ── transcript + commitments + outcome persisted ── follow-ups queued
```

## Data model

Entities (see `echoself/models.py`): User, PhoneNumber, VoiceProfile,
VoiceSample, UserPreferences, Goal, Reminder, ReminderOccurrence, CallRun,
CallTurn, Commitment, ConsentRecord, Integration, AuditEvent, AppState,
SimCallEvent. All timestamps are stored naive-UTC; IANA timezone strings are
stored wherever local rendering matters. Soft deletes on User, Reminder, Goal,
VoiceProfile; optimistic concurrency via `Reminder.version`.

## State machines

Declared and enforced in `echoself/domain/states.py`; every transition writes
an `AuditEvent`. Invalid transitions raise.

- **Reminder**: DRAFT → SCHEDULED → IN_PROGRESS → {COMPLETED, SNOOZED, SKIPPED,
  CANCELED, EXPIRED, FAILED}; recurring reminders roll terminal states back to
  SCHEDULED with a new occurrence.
- **CallRun**: QUEUED → LEASED → DIALING → RINGING → ANSWERED → CONVERSING →
  COMPLETED, with NO_ANSWER/BUSY/FAILED/CANCELED exits.

## Scheduling & reliability

`echoself/domain/scheduling.py`:

- **Durability**: a CallRun row *is* the job. Workers poll due rows.
- **Leasing**: compare-and-swap `UPDATE … WHERE status='QUEUED'`; only one
  worker wins. Leases expire (`LEASE_SECONDS`) and are reclaimed.
- **Idempotency**: unique `(occurrence, attempt)` key with a DB unique
  constraint — a duplicate tick or worker cannot double-dial.
- **Dispatch validation**: kill switch → reminder active → consent + verified
  phone → quiet hours (defer, don't drop) → daily cap → 5-min gap → dial.
- **Retries**: provider failures back off exponentially (1/2/4 min) up to
  `DISPATCH_MAX_ATTEMPTS`; no-answer/busy retries follow the per-occurrence
  policy (`1 + max_follow_ups`, capped at `MAX_CALLS_PER_OCCURRENCE`).
- **Reconciliation** (every tick): expired leases → re-queue; DIALING/RINGING
  past ring timeout → NO_ANSWER; conversations past max duration → forced
  TIMEOUT finalize; queued runs of canceled reminders → canceled.
- **Recurrence**: dateutil rrule evaluated in *local wall-clock time*, so
  "every day at 3 pm" stays 3 pm across DST transitions.

## Conversation runtime

`echoself/domain/calls.py` orchestrates answered calls. The LLM provider
(local deterministic policy, or OpenAI with structured outputs and automatic
fallback to the local policy) returns `{say, tool_calls, should_end_call}`.
**Every tool is validated server-side** — ownership, state-machine legality,
follow-up limits, minimum gaps — before anything persists. Tools:
getReminderContext, markReminderComplete, snoozeReminder, rescheduleReminder,
skipCurrentOccurrence, cancelReminder, scheduleFollowUpCall,
updateMotivationStyle, recordUserCommitment, endCall.

## Demo clock

Local mode stores a virtual-clock offset in the shared `app_state` table so the
API and worker observe the same time; all domain code reads `clock.now()`.
Production disables the clock endpoints and the offset is always zero.

## Local simulator

The browser "phone" (`web/app.js` + `/v1/sim/*`) polls for RINGING call runs,
answers through `answer_call`, and converses through `user_turn` — the exact
functions Twilio webhooks call. Busy/no-answer/hang-up paths are also exposed.

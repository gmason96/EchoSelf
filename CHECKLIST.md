# EchoSelf Implementation Checklist

Legend: [x] implemented & tested · [~] implemented, partial · [ ] not started

## Phase 1 — Foundation
- [x] Repository inspected (empty; fresh build)
- [x] Python package layout (`echoself/`), typed env configuration
- [x] Database layer (SQLAlchemy; SQLite local default, PostgreSQL via `DATABASE_URL`)
- [x] Full data model (User, PhoneNumber, VoiceProfile, UserPreferences, Goal, Reminder,
      ReminderOccurrence, CallRun, CallTurn, Commitment, ConsentRecord, Integration, AuditEvent)
- [x] Authentication (register/login/logout/me, scrypt hashing, signed session cookies, rate limiting)
- [x] Structured JSON logging with request IDs and phone-number redaction
- [x] Docker Compose (Postgres + Redis + api + worker) and Dockerfile
- [x] CI workflow (lint + typecheck-lite + tests)

## Phase 2 — Reminder domain
- [x] Reminder + CallRun state machines with validated, audited transitions
- [x] Natural-language interpretation (deterministic local parser behind LLM interface; OpenAI adapter)
- [x] Ambiguity detection (never silently schedule ambiguous dates)
- [x] Reminder CRUD + confirmation flow (interpret → editable proposal → create)
- [x] Recurrence (daily / weekdays / weekly / every-other-week) via dateutil.rrule
- [x] Durable DB-backed scheduler: leases, idempotency keys, uniqueness constraints
- [x] Worker loop + reconciliation (stale leases, stuck calls, canceled reminders, missed jobs)

## Phase 3 — Simulated call vertical slice
- [x] Local telephony simulator (ring, answer, no-answer, busy) using real domain services
- [x] Local voice simulator (deterministic synthetic voice metadata; browser TTS playback)
- [x] Runtime conversation agent (tool selection behind LLM interface; local deterministic policy)
- [x] Server-side validated tools: getReminderContext, markReminderComplete, snoozeReminder,
      rescheduleReminder, skipCurrentOccurrence, cancelReminder, scheduleFollowUpCall,
      updateMotivationStyle, recordUserCommitment, endCall
- [x] Follow-up scheduling with limits (max calls/occurrence, min gap, quiet hours)
- [x] Call history + transcripts + tool-action log in UI and API
- [x] Browser call simulator page (answer, converse by text, synthetic TTS, busy/no-answer triggers)
- [x] Demo clock (advance time deterministically in local mode)
- [x] End-to-end vertical-slice test (register → verify → enroll → create → call → snooze →
      follow-up → complete → history)

## Phase 4 — Real telephony (integration code present; needs credentials)
- [x] Twilio adapter: verification (Verify API), outbound calls, status webhooks, TwiML voice webhook
- [x] Twilio webhook signature verification
- [~] Media Streams bridge (interface + stub documented; conversation over media stream not wired)

## Phase 5 — Voice cloning (integration code present; needs credentials)
- [x] Consent flow (explicit consent records, versioned)
- [x] Sample recording/upload with size/format limits; playback; deletion
- [x] ElevenLabs adapter (create voice, TTS, delete voice)
- [x] Fallback synthetic voice

## Phase 6 — Real-time conversation
- [~] Turn-based conversation implemented end-to-end (text turns; browser TTS/STT)
- [ ] Streaming STT/TTS over telephony media streams (interfaces defined; not wired)
- [ ] Barge-in / VAD (browser sim only)

## Phase 7 — Production readiness
- [x] Security: authz on every resource, webhook signatures, masked logs, signed media URLs,
      consent enforcement, account/data deletion
- [x] Cost controls: per-user daily call cap, max call duration, follow-up caps, kill switch
- [x] Observability: structured logs, metrics counters, state-transition audit events
- [~] Terraform: skeleton for AWS (ECS/RDS/ElastiCache) — not applied
- [x] Runbook, security notes, provider setup, deployment docs

## Phase 8 — Calendar & personalization
- [x] Goals CRUD, commitments history, motivation styles, completion stats on dashboard
- [ ] Google Calendar OAuth integration (deferred; documented)

## Quality gates
- [x] Unit + integration + vertical-slice tests pass (`make test`)
- [x] Lint passes (`make lint`)
- [x] Local setup documented; demo runs through one command (`make demo`)

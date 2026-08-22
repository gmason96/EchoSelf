# ARCHITECTURE.md — Continuity system design (M2)

Fixed stack honored: FastAPI · Pydantic v2 · SQLAlchemy 2 · Alembic ·
Postgres 16 · pnpm monorepo (apps/web + packages/api + packages/core) ·
TanStack Query · OpenAPI-generated client · IaC in `infra/` · AWS-shaped,
local-first.

## C4 — Level 1: System context

```mermaid
graph TB
  Buyer["The Daughter<br/>(buyer, 52)"] -->|web| SYS[Continuity]
  Parent["The Mother<br/>(storyteller, 79)"] -->|plain phone call| SYS
  Family["Family members"] -->|magic link| SYS
  Staff["Operator / interviewer"] -->|ops console| SYS
  SYS --> Stripe[Stripe<br/>hosted checkout + webhooks]
  SYS --> Twilio[Twilio Voice/SMS<br/>hard-stopped: fake transport locally]
  SYS --> S3[(Object store<br/>S3 / local FS parity)]
```

## C4 — Level 2: Containers

```mermaid
graph TB
  subgraph web["apps/web (React+Vite, TanStack Query)"]
    LP[Landing] --> ARC[Family archive]
    ARC --> ADM[Ops console /admin]
  end
  subgraph api["server/ (FastAPI, Pydantic v2)"]
    PUB[public: funnel, checkout, webhook, auth]
    FAM[family surface: archive, schedule, export, sharing]
    STY[storyteller surface: next-call card, consent info]
    OPS[admin surface: QA queues, scorecard, refunds, audit]
    SVC[services: commerce · scheduling · callflow · interviewer<br/>pipeline · archive · deletion · bereavement · audit]
  end
  web -->|OpenAPI client packages/api| api
  api --> PG[(Postgres 16<br/>RLS per family)]
  api --> OBJ[(ObjectStore provider<br/>LocalFS ⇄ S3)]
  api --> PRV[Providers: payments · telephony ·<br/>transcription · notify · llm<br/>each: prod adapter + rich local fake]
```

`packages/core` = pure TS domain mirror (state machine tables, formatting,
types) — browser-global-free, lint-enforced, shared by web and tests.

## C4 — Level 3: the pipeline component (M5)

```mermaid
graph LR
  ORCH[CallOrchestrator] --> TEL[TelephonyProvider<br/>sim: persona-driven]
  ORCH --> CONS[ConsentGate<br/>required state]
  CONS -->|granted only| REC[RecordingStore<br/>encrypted]
  REC --> TRN[TranscriptionProvider] --> DIA[Diarizer] --> SEG[StorySegmenter]
  SEG --> QA[Admin QA gate] --> ARTF[ArtifactBuilder<br/>ffmpeg highlight/excerpt]
  ORCH --> ENG[InterviewerEngine<br/>arc · silence · ladders · abandon triggers]
```

## The session state machine — in full

One interview (session n of 4) per storyteller. Single source of truth:
`server/continuity/domain/statemachine.py`, mirrored read-only in
`packages/core/src/statemachine.ts` (drift = CI failure via openapi-check
fixture).

```mermaid
stateDiagram-v2
  [*] --> created: order paid
  created --> handoff_sent: buyer sends warm note
  handoff_sent --> handoff_confirmed: buyer confirms parent expects us
  handoff_confirmed --> scheduled: time set (tz-aware)
  scheduled --> reminded: T-24h tick (flag-gated sends)
  scheduled --> in_progress: call connects early
  reminded --> in_progress: call connects
  scheduled --> missed: no answer ×2 / no-show
  reminded --> missed: no answer ×2 / no-show
  in_progress --> completed: call ends ≥ min duration, consent held
  in_progress --> aborted_no_consent: consent declined
  in_progress --> dropped_midcall: line lost
  missed --> rebooking: buyer/ops triage
  aborted_no_consent --> rebooking: parent willing, retry
  aborted_no_consent --> canceled: parent unwilling
  dropped_midcall --> rebooking
  dropped_midcall --> completed: enough captured, family agrees
  rebooking --> scheduled: new time set
  created --> canceled
  handoff_sent --> canceled
  handoff_confirmed --> canceled
  scheduled --> canceled
  reminded --> canceled
  canceled --> [*]
  completed --> [*]
```

Guards (enforced in code, tested): `scheduled` requires future
`scheduled_for` + valid IANA tz; `in_progress` requires an active call row;
`completed` requires disposition + (if audio persisted) a consent grant;
transitions not in the table raise `IllegalTransition` and are audit-logged.
Refunds are ORDER-level, not a session state: refund policy consumes session
states (see Commerce).

## Data model (ADVERSARY-reviewed for tenancy before migrations)

Tenant = `families`. **Every tenant-owned table carries `family_id` +
Postgres RLS policy** (`family_id = current_setting('app.family_id')::uuid`,
staff bypass via `app.is_staff`). RLS means cross-tenant leakage requires
*both* an app bug *and* a policy bug — defense in depth proven by test
(`pytest -m tenancy` asserts leakage is impossible even when service code is
called with a hostile family id).

Tables (columns abridged; authoritative source = `server/continuity/models/`):
- **families** (status: active|memorial|pending_deletion|deleted)
- **people** (role: buyer|storyteller|family; contact, tz, prefs, hearing notes)
- **staff** (ops console identities; argon2; NOT tenant-scoped)
- **magic_links** (token_hash, purpose, single-use, expiry)
- **orders / refunds / webhook_events** (webhook_events stores payload_hash:
  same-id+same-hash replay = no-op; same-id+different-hash = flagged L-003)
- **custody_subscriptions** (renewal records; export NEVER gated on status)
- **interviews / interview_transitions** (the machine + append-only audit)
- **calls** (disposition, quality_flag incl. landline_degraded, robot_suspicion)
- **consent_events** — append-only (DB trigger blocks UPDATE/DELETE)
- **recordings** — DB trigger refuses INSERT unless a `granted` consent event
  exists for the call: consent-as-architecture at the deepest layer we own
- **transcripts / redactions / stories** (QA statuses)
- **artifacts** (QA gate before `delivered`)
- **share_grants** (role matrix, revocable)
- **reminders** (default-OFF flag; suppressed sends recorded, not dropped)
- **memorial_records / deletion_requests** (7-day undo, verified sweep receipt)
- **audit_log** (every recording read: actor, object, at, ip)
- **funnel_events** (public, non-tenant; the only unauthenticated writes,
  rate-limited)

ADVERSARY findings on the model (fixed pre-migration): (1) `magic_links`
originally keyed to person without family — a used link's session must pin
BOTH person and family to stop a storyteller shared into two families from
crossing scopes → session tokens embed (person, family, role). (2) export
bundles must include `consent_events` or the exported archive can't prove its
own provenance → included. (3) `audit_log` itself must be tenant-visible
(family can see who listened) but writes must not be blockable by RLS →
policy: family SELECT-only, system INSERT via bypass role.

## Cross-cutting

- **AuthN:** buyers/family via email magic link; storyteller via SMS magic
  link (fake transport locally) or buyer-mediated access; staff via argon2
  password + server-side session. All sessions: signed httponly cookies.
- **AuthZ:** role matrix in `domain/rbac.py`; FastAPI dependency resolves
  (person, family, role) and sets RLS GUCs per transaction.
- **Providers (D5):** payments/telephony/transcription/notify/llm/objectstore
  — prod adapter + deterministic rich fake each; hard stops mean fakes carry
  local truth; contract tests run against fakes; prod adapters are thin.
- **Observability:** structlog JSON w/ request ids → stdout; Prometheus
  `/metrics`; OTel spans (console/OTLP exporter switch); Grafana dashboard in
  `infra/compose.prod.yml`.
- **Migrations:** 7 Alembic steps (identity → commerce → scheduling →
  pipeline+consent triggers → archive → bereavement/deletion → RLS), each
  down-reversible; drill in CI.
- **IaC:** `infra/terraform` (VPC-less minimal: ECS-on-Fargate service, RDS
  Postgres, S3 w/ SSE-KMS + versioning, CloudFront for web) — validated in CI
  if the terraform binary is obtainable, else statically checked (documented).

## Failure-mode stances (decided now)

- Postgres down mid-write → transactions only; no dual-write to object store
  before DB commit of the owning row (recording bytes land under a temp key,
  promoted after commit; orphan sweeper deletes unpromoted keys).
- Stripe replay storm → webhook_events idempotency + rate limit; processing
  is transactional with the event row.
- Twilio dies mid-call → `dropped_midcall` path; partial audio persists only
  if consent was already granted; rebook flow triggers.
- Backup/restore → nightly pg_dump + object-store versioning; drill in CI
  restores and checksums.

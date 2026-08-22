# AUDIT.md — M0 Foundations Audit (2026-08-22)

## What exists

| Asset | Lines | Verdict |
|---|---|---|
| `storefront/app/main.py` | 266 | **Rebuild.** Single-file cash register: no auth, no tenancy, no migrations, raw SQL, no rate limiting, spoofable intake (`/api/intake` accepts any payload, no purchase linkage verification). Its *schema ideas* (events, purchases, intakes, sessions) and Stripe wiring seed M2/M3. |
| `storefront/static/*.html` | 287 | **Port.** Copy is the strongest asset in the repo (honesty block, plain-English promise, FAQ). Landing page becomes `apps/web` marketing surface with the same voice; intake becomes an authenticated post-purchase flow. |
| `INTERVIEWER_GUIDE.md`, `kit/*` | — | **Reuse as specification.** The guide is M5's behavioral spec (arc, silence tolerance, ladders, abandon triggers); SCHEDULING_TEMPLATES is M4's state-machine content; CALL_LOGISTICS's consent script becomes consent-as-architecture; ARTIFACT_WORKFLOW seeds M6's pipeline. |
| `SCORECARD.md` | — | **Reuse.** Gate formulas wire directly into the M7 ops console. |
| `DECISION.md`, `DILIGENCE.md`, `LAUNCH_KIT.md`, `RUNBOOK.md`, `BUILD_BACKLOG.md` | — | Keep as-is (mission history + launch assets). RUNBOOK superseded at M10 by ops runbook. |
| IaC / monorepo | — | **None exists.** Greenfield per M2. |

## Environment constraints (verified by running, not assumed)

- **Python 3.11.15, Node 22.22.2, pnpm 10.33.0** — fixed stack fits.
- **No Docker daemon** (CLI present, socket absent). Consequences: no
  testcontainers, no compose runtime, no LocalStack container. Mitigation:
  real local **PostgreSQL 16.13** installed and running (integration tests hit
  real Postgres — higher fidelity than testcontainers, not lower); compose +
  IaC still authored for prod-shaped environments and validated statically.
- **Playwright chromium pre-installed** (`/opt/pw-browsers`) — real E2E possible.
- **ffmpeg installed** (artifact pipeline). **Whisper**: real model download/run
  is possible but slow; transcription goes behind a provider interface with a
  deterministic local fake for tests + real adapter (see DECISION_LOG D5).
- **No terraform / k6 binaries.** Attempt binary download at M2/M8; if the
  proxy blocks, documented descope (IaC statically validated; load via async
  Python generator with measured p95).
- **Hard stops honored**: Stripe stays test-mode; Twilio adapter never dials
  (fake transport locally; real transport code ships behind absent-credential
  guard); nothing deploys or sends.

## Build plan & token budget (total usable ≈ 12.5M after 15% reserve)

| Gate | Scope | Budget |
|---|---|---|
| M0 | This audit, DoD contract, logs | 0.3M |
| M1 | Competitive teardown + design system | 0.6M |
| M2 | Architecture, monorepo skeleton, data model, migrations, IaC | 0.9M |
| M3 | Identity, tenancy, commerce (+tests) | 1.6M |
| M4 | Scheduling & handoff state machine (+tests) | 1.2M |
| M5 | Interview pipeline + call-sim harness | 1.8M |
| M6 | Archive, artifacts, bereavement path, web app | 1.6M |
| M7 | Ops console & trust machinery | 1.0M |
| M8 | Hardening gauntlet | 2.0M |
| M9 | Compliance pack | 0.4M |
| M10 | Launch readiness review | 0.8M |

Overrun rule: a milestone projected to exceed remaining-minus-reserve triggers
a written STEWARD descope before it starts. Testing, consent, and trust
machinery are never on the descope table.

## M0 seat findings

- **ARCHITECT:** the storefront's flat-file approach was right for its mission
  and wrong for this one; keep its *shape* (thin API, static-friendly pages)
  in the rebuild. Monorepo boundaries per DECISION_LOG D2.
- **ADVERSARY:** current `main.py` would fail M3 instantly — unauthenticated
  `/api/intake` (fabricate intakes for any Stripe session id), unbounded
  `/api/event` (spam vector), no idempotency beyond `ON CONFLICT`, secrets in
  `.env` with no rotation story. All logged in DEFECT_LEDGER (L-001..L-004) as
  rebuild requirements with regression tests due at M3.
- **THE DAUGHTER:** (pre-product) the landing copy passes her; the intake form
  asking for her mother's phone number *before any trust is built* is abrupt —
  M3 must sequence trust before extraction (welcome → promise → then details).
- **THE MOTHER:** nothing faces her yet; flags reserved for M4/M5.
- **THE SKEPTIC:** verified — Postgres 16.13 answers on 127.0.0.1; ffmpeg on
  PATH; chromium present; docker daemon genuinely absent (connection refused,
  not misconfigured). Budget table sums to 12.2M ≤ 12.5M usable. Passes.
- **THE STEWARD:** burn to date negligible; plan approved; first descope watch
  item is M8 (largest, least compressible).

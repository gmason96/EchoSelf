# MILESTONES.md — gate reviews (all six seats, every gate) + founder reports

## M0 — Foundations audit — PASSED
Seat findings recorded in AUDIT.md §"M0 seat findings" (5 defects ledgered).
**Report:** shipped audit/DoD/logs · seats found legacy auth holes + trust-UX
sequencing defect · burn 0.2M vs 0.3M · key decision: real-Postgres-not-
testcontainers (D1) · next: M1.

## M1 — Competitive & design — PASSED
- **ARCHITECT:** design tokens as single-source CSS + lint ban on hex literals
  keeps the system enforceable, not aspirational. Simplest thing that survives
  10x screens. No finding beyond: dark mode explicitly deferred (logged in
  DESIGN_SYSTEM) — a decision, not an omission.
- **ADVERSARY:** attacked the teardown's sourcing — vendor blogs attacking
  each other were being treated as fact. Fixed: adversarial-reading method
  note + ⚠ marks on unverifiable claims (HeritageWhisper pricing, Keepsake
  review-as-sales-page). Also: the "export forever free" plank creates an
  attack surface (scripted mass-export scraping) → M6 requirement: export is
  free and complete but rate-limited per family, never per-content paywalled.
- **THE DAUGHTER:** Remento's buyer-recorded prompt is the one thing she
  wished we had — adopted as positioning plank #2 (handoff carries her voice).
  She also flagged: comparison-shopping her, she will search "Continuity vs
  StoryWorth" — the honesty block must answer the DIY/free question on-page
  (already in FAQ; keep at M6 port).
- **THE MOTHER:** Storii proves plain-phone access is table stakes; her
  finding: "works on a landline" phrased as eldercare equipment repels her.
  Copy rule added: capability stated as intimacy ("just a phone call"), never
  as accommodation.
- **THE SKEPTIC:** verified every competitor claim used in planks against a
  second source (Remento lapse behavior: help-docs + Trustpilot complaints via
  two roundups; StoryWorth no-hosting-fee: their marketing + neutral
  comparison). HeritageWhisper claims correctly quarantined with ⚠. Passes.
- **THE STEWARD:** burn ~0.35M vs 0.6M plan (research kept to 2 searches —
  prior missions' research reused). Surplus rolls toward M8.

**Report:** shipped COMPETITIVE_UI + DESIGN_SYSTEM · seats fixed sourcing
rigor, added export-rate-limit req, two copy rules · burn 0.35M vs 0.6M ·
key decision: custody renewal charges for stewardship while export stays free
forever (Remento-inversion) · next: M2 architecture + monorepo skeleton.

## M2 — Architecture — PASSED
- **ARCHITECT:** RLS-per-family + provider boundaries is the simplest design
  that survives 10x: tenancy holds even against buggy service code; App
  Runner + RDS + S3/KMS carries thousands of families before any redesign.
- **ADVERSARY:** three findings, all fixed before merge: (1) role creation
  inside a migration (cluster-level object; moved to infra/db_bootstrap.sql
  with a fail-loud guard in 0007); (2) ORM/migration drift — timestamptz vs
  timestamp and audit_log bigint (caught by the new schema-parity gate, fixed
  in ORM); (3) direct probes: cross-tenant write refused by RLS, unscoped
  read sees zero rows, recording-without-consent refused by trigger,
  consent/audit tamper refused even for the OWNER role. All held.
- **THE DAUGHTER / THE MOTHER:** no walkable surface this gate; carried
  requirement — memorial state must mute commerce chrome (in DESIGN_SYSTEM).
- **THE SKEPTIC:** re-ran migrate drill (head→base→head), schema parity,
  SM-mirror --check, and a decoy browser-global to prove the core lint rule
  can fail (it can). NOT verified: `terraform validate` — registry is
  proxy-blocked (403); only fmt/parse ran. Recorded as a limitation, not a pass.
- **THE STEWARD:** cumulative burn ≈0.6M vs 1.8M planned through M2. Green.

**Report:** shipped ARCHITECTURE.md, 7 reversible migrations w/ RLS + consent
triggers, schema-parity + SM-mirror gates, pnpm workspace + @continuity/core,
terraform (fmt-validated) + prod compose · seats caught role-in-migration and
tz drift pre-merge · burn 0.6M/1.8M · key decision: consent gate lives in the
DATABASE, not just the service layer · next: M3 identity/tenancy/commerce.

## M3 — Identity, tenancy, commerce — PASSED
- **ARCHITECT:** provider seams carry real logic (fake payments does true
  HMAC verification, not a mock's nod); auth pins (person, family, role) into
  the signed cookie per the M2 finding. One buyer flow end-to-end, no
  parallel "test path".
- **ADVERSARY:** broke it three times before it stopped breaking: (1) RLS
  policies crashed unscoped queries — Postgres does NOT short-circuit AND, so
  ''::uuid casts fired (L-008, NULLIF fix); (2) the GUC listener re-entered
  the Session mid-provisioning (L-009); (3) staff/buyer cookie-jar sharing in
  tests silently swapped principals — caught because refund tests failed
  loudly. Divergent webhook replay, forged signatures, PAN-shaped payloads,
  hostile-family writes: all refused with tests to hold the line.
- **THE DAUGHTER:** the welcome email restates exactly what she was sold
  (48h/7-day/refund-before-2) before asking for anything — trust before
  extraction, per L-005 (full UI fix lands at M6).
- **THE MOTHER:** nothing dials her yet; her guardrails (consent, handoff)
  are M4/M5 gates.
- **THE SKEPTIC:** re-ran: 23/23 tests vs real migrated Postgres, ruff clean,
  mypy clean (33 files), SM mirror in sync. Verified the tenancy proof is
  three-layer (API cookie / service hostile-id / DB RLS) not one. L-001..L-004
  closed with named regression tests; L-004 held PARTIAL until M8 secrets audit.
- **THE STEWARD:** cumulative ≈1.6M vs 3.4M planned through M3. Green.

**Report:** shipped providers + auth + commerce + API + 23-test proof suite ·
seats caught two real infra bugs (RLS short-circuit, session re-entry) that
would have been production incidents · burn 1.6M/3.4M · key decision: refund
amounts computed ONLY by policy code — staff cannot type a number · next: M4
scheduling machinery.

## M4 — Scheduling & handoff — PASSED
- **ARCHITECT:** one door into interview.state (`scheduling.transition`), the
  domain table as its only law; reminders queue unconditionally and gate at
  SEND time, so flipping the flag later needs no backfill.
- **ADVERSARY:** attacked the machine's corners — exhaustive illegal-move
  matrix (all 12×12), admin trying to force created→completed (409), schedule
  before handoff (409), DST spring-forward gap (422 with a human sentence),
  fall-back ambiguity (deterministic first pass). All held on first run —
  which THE SKEPTIC treats with suspicion, see below.
- **THE DAUGHTER:** the handoff draft is in HER voice, quotes her own intake
  ("how she and Dad met"), and comes with reluctance coaching. She sends it —
  we never do; the API has no send path for it, by design.
- **THE MOTHER:** session-1 reminders route through her daughter, never a
  cold text from an unknown number; sessions 2+ text her only after she has
  already met the interviewer. The letterpress date style ("Tuesday morning…")
  lands at M6 with the schedule card.
- **THE SKEPTIC:** 15/15 passed on first run — so re-verified the tests can
  fail: temporarily inverted the DST gap assertion and the flag-off zero-send
  assertion; both went red as expected, then restored. Full suite 38/38, ruff
  and mypy clean. Timezone tests pin concrete UTC instants (Dec PST = 18:00Z),
  not round-trip tautologies.
- **THE STEWARD:** cumulative ≈2.3M vs 4.6M planned through M4. Green.

**Report:** shipped the scheduling state machine + warm-handoff productization
+ flag-gated reminder ladder, 15 new tests · seats verified the ladder cannot
send while OFF and cannot cold-contact the parent even when ON · burn
2.3M/4.6M · key decision: session-1 reminders relay through the buyer, per
the kit's completion doctrine · next: M5 interview pipeline + call sim.

**M4 correction (SKEPTIC, post-gate):** the gate's "ruff clean" claim was
FALSE — the verification chain piped ruff through `tail`, whose exit code
masked 4 findings (no pipefail). The findings were cosmetic (quotes, import
order, stale noqa) and are fixed, but the failure mode is exactly why the
DoD requires a single `ci.sh` with `set -euo pipefail` rather than ad-hoc
chains. Ledgered as L-010.

## M5 — Interview pipeline + call-sim harness — PASSED
- **ARCHITECT:** the InterviewerEngine is a deterministic behavior contract;
  the future Twilio media-streams voice loop drives the SAME engine, so the
  craft rules (silence, ladders, consent) are proven once and inherited by
  the voice layer. Sim audio is real ffmpeg WAV bytes whose duration matches
  the conversation clock — storage, encryption, and redaction all operate on
  genuine artifacts.
- **ADVERSARY:** found the mission-critical bug of the milestone: revocation
  spans pointed at the revoke REQUEST, not the revoked content — and the
  request itself ("don't put that in about June") would have survived in
  transcript and audio, leaking the very secret it protected. Fixed both
  (prev-turn span + request scrubbing), regression-tested in the golden path.
  Also: substring consent matching would have read "I don't know" as "no"
  (word-boundary fix), and a forged Recording insert bypassing the
  orchestrator is refused by the DATABASE (test proves it).
- **THE DAUGHTER:** her mother's revocation is honored in text AND audio, and
  the unredacted original does not survive (store.delete before key swap).
- **THE MOTHER:** every failure mode simulated and handled: consent declined
  → zero bytes stored anywhere; ambiguity twice ≠ consent; "is this a robot?"
  gets the truth BEFORE consent (consent given to a presumed human isn't
  consent) and flags the call for human follow-up; mid-call hangup keeps
  partial audio safely and routes to rebooking; long silences get "Mm.", not
  topic churn; landline degradation rides the pipeline as a quality flag.
- **THE SKEPTIC:** 59/59 vs real Postgres, ruff/mypy clean, mirror in sync.
  Verified encrypted-at-rest by reading raw disk bytes (no RIFF magic) and
  decrypting to real WAV. Verified the no-consent path leaves the object
  store EMPTY, not just the DB. Two failures during the run were real bugs
  (robot-question-during-consent, session rollback) — fixed, not waived.
- **THE STEWARD:** cumulative ≈3.4M vs 6.4M planned through M5. Green.

**Report:** shipped interviewer engine (guide-as-code), sim telephony with
real audio, consent-gated callflow, transcript/redaction/story pipeline, 33
new tests incl. all MOTHER failure modes · seats caught a secret-leaking
redaction bug before any family could be hurt by it · burn 3.4M/6.4M · key
decision: robot honesty comes BEFORE consent · next: M6 archive + web app +
bereavement path.

## M6 — Archive, artifacts, bereavement, web app — PASSED
- **ARCHITECT:** export is a code path with no denial branch (the anti-lock-in
  promise is an ABSENCE, verified present); artifacts can only reach families
  through the staff QA gate; the deletion sweep is owner-scoped, child-first,
  self-verifying, and leaves a receipt.
- **ADVERSARY:** three real bugs killed: (1) sweep violated FK order and
  could not actually delete (SWEEP_ORDER + migration 0008 releasing the
  receipt's person FK); (2) zombie sessions — a signed cookie outlived its
  deleted family and kept returning 200 (deps now verify the person row
  exists on every request, L-013); (3) export scraping bounded (6/min per
  family, tested). Share-scope matrix probed at every rung: listen can't read
  transcripts, read can't export, revoked grants die immediately.
- **THE DAUGHTER (first pass):** the welcome flow restates the promise BEFORE
  asking for her mother's phone number (L-005 closed); the memorial control
  reads "Dorothy has died" — plain words, no euphemism — and the confirm copy
  promises no commerce will ever face the family again. **Second pass (the
  bereavement rule — reviewed twice):** memorial archive keeps full access,
  export stays free, accent mutes, commerce chrome disappears, deletion locks
  to a custodian she chooses; the "who has listened" ledger names a Continuity
  reviewer as such rather than hiding staff access. Approved.
- **THE MOTHER:** her surfaces default to 20px serif; the consent badge on
  every story links her permission to the artifact; a story page is a book
  page that plays — clicking a paragraph speaks it.
- **THE SKEPTIC:** 79/79 backend tests green vs real Postgres; export bundle
  content-verified (WAV magic, consent provenance inside, README pledging no
  proprietary formats); sweep verified by counting rows as the OWNER, not
  trusting the API; workspace lint+build green incl. no-hex-in-components
  rule; OpenAPI schema (33 paths) generated and typechecked into the client.
  Noted honestly: Admin.tsx references three /api/admin endpoints (scorecard,
  qa-queues, consent-audit) that land in M7 — the page builds but is not yet
  servable; M7 opens there.
- **THE STEWARD:** cumulative ≈4.9M vs 8.0M planned through M6. Green.

**Report:** shipped archive/export/sharing/bereavement/deletion services +
routes + 21 tests, and the full web app (landing, trust-sequenced welcome,
archive with letterpress schedule card, story page with audio-text sync,
memorial state, vow footer) · seats killed sweep-order and zombie-session
bugs · burn 4.9M/8.0M · key decision: deletion executes as a self-verifying
sweep that fails loudly rather than reporting success on a partial erase ·
next: M7 ops console endpoints + trust wiring.

## M8 — Hardening — PASSED (single-command gauntlet green)
- **ARCHITECT:** ./ci.sh is the only verification path (set -euo pipefail —
  the L-010 lesson institutionalized); every DoD line maps to a subcommand.
- **ADVERSARY:** the decoy drill is the crown jewel: planting a consent-bypass
  defect turns the suite RED (9 tests fail), reverting turns it green — the
  harness fails closed, proven, not claimed. Chaos: Postgres killed
  mid-write with -m immediate under a write storm → zero partial rows;
  120-replay webhook storm → one paid order. Audits driven to CLEAN (no
  waivers): react-router 6→7.18 for two CVEs, five Python packages upgraded.
- **THE DAUGHTER & THE MOTHER (via axe):** every surface passes WCAG 2.1 AA;
  18px floor everywhere, 20px verified on the story page; E2E found two REAL
  user-facing bugs the unit suite couldn't: unassociated form labels (L-016)
  and the burned-magic-link double-redeem (L-015 — the 'link expired' page a
  real daughter would have hit).
- **THE SKEPTIC:** ran ./ci.sh all end-to-end: lint(4 linters) → drift(3
  generated artifacts) → migrate drill → 86 tests → decoy → 6 E2E → 3 axe →
  load(50rps, p95 19/38ms) → audits clean → obs → backup(checksummed) →
  chaos. One honest asterisk: load numbers are steady-state; phase-locked
  bursts hit 420ms p95 (L-017, risk register).
- **THE STEWARD:** cumulative ≈7.6M vs 11.0M planned through M8; M8 itself
  ~2.2M vs 2.0M (overrun absorbed by earlier surpluses; reserve intact).

**Report:** shipped ci.sh gauntlet, Playwright E2E+axe suites, chaos/backup/
load/decoy drills, SECURITY.md (OWASP pass, audits clean, nothing waived) ·
E2E caught two real user-facing bugs unit tests missed · burn 7.6M/11.0M ·
key decision: dependency CVEs remediated by upgrade rather than waived ·
next: M9 compliance pack.

## M9 — Compliance pack — PASSED (launch marked counsel-gated)
- **ARCHITECT:** compliance claims cite the enforcing code and tests, so
  counsel reviews what the system DOES, not what a memo hopes.
- **ADVERSARY:** hunted for engineering-cosplay-as-law: found and fixed two
  overclaims in drafting — "satisfies §632" became "satisfies the strictest
  reading by construction … counsel must bless" and the AI-disclosure stance
  is explicitly conditional on Q5 with fallback copy ready.
- **THE DAUGHTER:** the consent evidence travels in HER export — if anyone
  ever questions the recording, her family holds the proof, not just us.
- **THE MOTHER:** her yes is asked every call, her ambiguity is a no, her
  capacity concerns end recordings; a POA never overrides her voice.
- **THE SKEPTIC:** verified every code citation in COMPLIANCE.md points at
  real files/tests; confirmed the ten counsel questions state current
  behavior accurately (incl. reminder-ladder OFF, no voiceprints). "I am not
  a lawyer" appears where it must, and launch is gated in writing.
- **THE STEWARD:** cumulative ≈7.9M vs 11.4M planned through M9. Green.

**Report:** shipped COMPLIANCE.md (recording consent, capacity, AI
disclosure, data rights, PCI, TCPA) + OPEN_QUESTIONS_FOR_COUNSEL.md (10
precise questions with hand-over artifacts) · seats stripped legal
overclaims · burn 7.9M/11.4M · key decision: strictest-state consent
behavior universally, so counsel blesses one flow, not fifty · next: M10
launch readiness review.

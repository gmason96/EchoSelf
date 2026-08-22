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

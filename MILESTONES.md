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

# DEFINITION_OF_DONE.md — the contract. Green means THE SKEPTIC re-ran it.

Every line has a command. "It should work" is not a state of the world.
Checkboxes are ticked only at M10's fresh re-run (LAUNCH readiness), by THE
SKEPTIC, from a clean checkout. Milestones tick their own lines provisionally.

## Build & static gates
- [ ] `./ci.sh lint` — ruff + mypy (server), eslint + tsc (web/core/api), zero errors
- [ ] `packages/core` is browser-global-free: eslint `no-restricted-globals` rule proves it (`./ci.sh lint`)
- [ ] OpenAPI client in `packages/api` regenerates clean from live schema with no diff: `./ci.sh openapi-check`
- [ ] `pnpm build` produces production web bundle

## Data layer
- [ ] Alembic history ≥ 6 migrations; full downgrade→upgrade round-trip passes: `./ci.sh migrate-drill`
- [ ] Tenancy: cross-tenant access provably impossible — every API resource test asserts 404/403 for a second family's authenticated user: `pytest -m tenancy`
- [ ] Deletion: after family deletion, zero rows across all tables + object store for that tenant, proven by sweep query: `pytest -m deletion`
- [ ] Backup/restore FOR REAL: `./ci.sh backup-drill` (pg_dump → drop db → restore → row-count + checksum parity)

## Consent as architecture
- [ ] Recording bytes cannot persist without a consent event recorded for that call: attempt without consent raises + stores nothing: `pytest -m consent`
- [ ] Consent revocation ("take that out") redacts segment from transcript + audio artifacts: `pytest -m consent`
- [ ] Consent state is append-only (no UPDATE/DELETE on consent_events; DB trigger enforced): `pytest -m consent`

## Commerce
- [ ] Stripe webhooks idempotent under replay AND divergent-payload replay is flagged: `pytest -m commerce`
- [ ] Published refund policy is executable: full refund pre-session-2, per-session refund after, enforced by code with tests: `pytest -m commerce`
- [ ] PCI scope: no card data touches our surfaces (Stripe-hosted checkout only); grep-proof + test that no endpoint accepts PAN-shaped input: `pytest -m commerce`

## Scheduling machine (the kill-risk machinery)
- [ ] Full state machine (purchased→handoff→scheduled→reminded→completed/missed→rebooked→…) with illegal-transition table proven: `pytest -m scheduling`
- [ ] Timezone correctness incl. DST boundary and cross-zone buyer/parent: `pytest -m scheduling`
- [ ] Reminder ladder behind default-OFF flag; OFF means zero sends even when due: `pytest -m scheduling`

## Interview pipeline
- [ ] Call-sim harness runs the FULL pipeline E2E with zero real calls: purchase→handoff→schedule→call(sim)→consent→record→transcribe→diarize→stories→artifact→archive: `pytest -m callsim`
- [ ] THE MOTHER's failure modes simulated & handled: mid-call hangup (partial audio persisted safely + rebook path), pure silence, "is this a robot?", landline audio quality flag: `pytest -m callsim`
- [ ] Interviewer behavior implements INTERVIEWER_GUIDE: arc coverage, silence tolerance ≥ configured seconds, ladder ordering, abandon-script triggers: `pytest -m interviewer`

## Archive & artifacts
- [ ] Export: one click yields complete bundle (all audio, transcripts, metadata, consent record) — content-verified against DB, no auth wall beyond the family's own: `pytest -m archive`
- [ ] Sharing permissions: role matrix enforced (buyer/storyteller/family/admin): `pytest -m archive`
- [ ] Bereavement path: memorial state freezes deletion-by-accident, preserves access, custody transfer works: `pytest -m bereavement`
- [ ] 24h artifact generation with admin QA gate (nothing auto-sends unreviewed): `pytest -m artifacts`

## Hardening
- [ ] Unit+integration green vs real Postgres: `./ci.sh test`
- [ ] Playwright E2E: golden path + top-5 failure paths: `./ci.sh e2e`
- [ ] Every DEFECT_LEDGER class regression-tested (table in ledger cites test ids)
- [ ] Harness fails closed: `./ci.sh decoy` plants a consent-bypass defect and PROVES the suite goes red
- [ ] Load: stated profile met — p95 < 250ms on archive read, < 400ms on writes at 50 rps sustained 60s: `./ci.sh load`
- [ ] Security: rate limits on auth/webhook/public endpoints (tested), OWASP top-10 checklist with evidence, `pip-audit` + `pnpm audit` clean or waived in writing: `./ci.sh audit`
- [ ] WCAG 2.1 AA on storyteller + buyer surfaces via axe in Playwright; storyteller surfaces ≥18px type & ≥7:1 contrast BY DEFAULT: `./ci.sh a11y`
- [ ] Observability: structured JSON logs w/ request ids, /healthz + /readyz, Prometheus metrics, Grafana dashboard JSON + compose: `./ci.sh obs-check`
- [ ] Chaos: Postgres killed mid-write → no partial state, clean recovery; Stripe replay storm; restore-from-backup drill: `./ci.sh chaos`
- [ ] Single command runs the whole gauntlet: `./ci.sh all`

## Trust & compliance
- [ ] DATA_PROMISE.md maps every landing-page promise → enforcing code + test, no unmapped promises
- [ ] Audit log on every recording read (who listened, when), queryable in ops console: `pytest -m trust`
- [ ] COMPLIANCE.md + OPEN_QUESTIONS_FOR_COUNSEL.md exist; launch marked counsel-gated
- [ ] GO_NO_GO.md exists; SKEPTIC countersigns every line

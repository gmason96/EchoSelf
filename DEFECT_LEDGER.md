# DEFECT_LEDGER.md — every real defect found, each with a regression test

Rule (M8 gate): every ledger CLASS gets a regression test named here.
Status: OPEN → FIXED(commit) → REGRESSION-TESTED(test id).

| ID | Found by | Class | Defect | Status |
|---|---|---|---|---|
| L-001 | ADVERSARY@M0 | authz | Legacy `/api/intake` accepts fabricated intakes for any Stripe session id — no purchase↔intake linkage proof | REGRESSION-TESTED: test_intake_requires_buyer_auth, test_double_intake_conflicts, magic-link pinning in test_tenancy |
| L-002 | ADVERSARY@M0 | abuse | Legacy `/api/event` unbounded/unauthenticated — spam + storage exhaustion vector | REGRESSION-TESTED: typed FunnelIn + rate limits (test_auth_rate_limit_engages) |
| L-003 | ADVERSARY@M0 | idempotency | Legacy webhook relies solely on `ON CONFLICT`; replay of a *modified* payload with same session id silently ignored rather than flagged | REGRESSION-TESTED: test_divergent_replay_is_flagged_not_processed |
| L-004 | ADVERSARY@M0 | secrets | `.env` secrets with no rotation/scoping story; webhook secret optional-empty default | CLOSED@M8: SECURITY.md secrets section + ci.sh audit secret-grep + rotation story documented |
| L-005 | THE DAUGHTER@M0 | trust-UX | Post-purchase intake demands mother's phone number before any trust sequence | OPEN → M6 |
| L-006 | parity-gate@M2 | schema-drift | ORM created_at lacked timezone=True; audit_log.id Integer vs bigserial | FIXED → regression = check_schema_parity.py in ci.sh |
| L-007 | ADVERSARY@M2 | infra | CREATE ROLE inside migration would half-apply RLS on clusters without CREATEROLE | FIXED → guard in 0007 + db_bootstrap.sql |
| L-008 | test-run@M3 | rls | RLS policy relied on AND short-circuit; unscoped queries crashed on ''::uuid cast | REGRESSION-TESTED: NULLIF policies + test_unscoped_session_sees_nothing |
| L-009 | test-run@M3 | session-safety | RLS GUC listener re-entered Session during connection provisioning | REGRESSION-TESTED: whole suite exercises listener on every transaction |
| L-010 | SKEPTIC@M4 | verification | Gate ran `ruff \| tail` without pipefail — exit status masked, false green reported | REGRESSION-TESTED: ci.sh uses set -euo pipefail; decoy drill proves red propagates |
| L-011 | ADVERSARY@M5 | consent | Revocation span pointed at the revoke request, not the content; request text naming the secret survived redaction | REGRESSION-TESTED: test_golden_path_full_pipeline (June gone from text+audio) |
| L-012 | ADVERSARY@M5 | consent | Substring consent matching read "I don't know" as the word no | REGRESSION-TESTED: test_ambiguous_consent_twice_is_not_consent |
| L-013 | ADVERSARY@M6 | auth | Signed session cookie outlived its deleted family — zombie 200s on tombstone | REGRESSION-TESTED: test_executed_sweep... asserts post-sweep 401 |
| L-014 | test-run@M6 | deletion | Sweep deleted parent tables before children (FK violation) — deletion promise unexecutable | REGRESSION-TESTED: test_executed_sweep_leaves_zero_tenant_rows_and_empty_store |
| L-015 | E2E@M8 | auth-ux | Duplicate redeem POST (StrictMode double-effect; same class as mail-scanner prefetch) burned single-use magic links — real buyers would see 'link expired' | REGRESSION-TESTED: golden E2E + useRef guard in Welcome.tsx |
| L-016 | E2E+axe@M8 | a11y | Form labels not associated with inputs on Welcome/Archive/Admin — screen readers got naked fields | REGRESSION-TESTED: axe suite (WCAG AA) green on all surfaces |
| L-017 | load@M8 | performance | Phase-locked 1Hz load bursts produced 420ms p95 (steady-state is 15-38ms) — single instance has limited burst absorption | NOTED: GO_NO_GO risk register; k6-style burst profile is a post-launch follow-up |
| L-018 | fresh-machine@setup | packaging | pyproject lacked package discovery; setuptools refused flat layout (`alembic/`+`continuity/`) on clean install | FIXED: explicit `[tool.setuptools.packages.find]` |
| L-019 | fresh-machine@setup | deps | `email-validator` used by EmailStr but never declared — installed ad hoc on the build machine only | FIXED: `pydantic[email]` extra |
| L-020 | fresh-machine@setup | portability | Ports 5432/8000/5173 hardcoded in conftest, vite proxy, playwright, e2e helpers — on a multi-project machine the suite pointed at ANOTHER project's database and API | FIXED: single source (`.env.local`), every consumer reads env; dev-setup picks free ports |
| L-021 | fresh-machine@setup | repo-hygiene | 8,538 `node_modules` files + `dist/` committed; fresh checkout materialized a corrupt pnpm tree (missing `node-releases`, stale vite optimizer) | FIXED: untracked, .gitignore rewritten, tsconfig `types` scoped |

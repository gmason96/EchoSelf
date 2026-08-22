# DEFECT_LEDGER.md — every real defect found, each with a regression test

Rule (M8 gate): every ledger CLASS gets a regression test named here.
Status: OPEN → FIXED(commit) → REGRESSION-TESTED(test id).

| ID | Found by | Class | Defect | Status |
|---|---|---|---|---|
| L-001 | ADVERSARY@M0 | authz | Legacy `/api/intake` accepts fabricated intakes for any Stripe session id — no purchase↔intake linkage proof | OPEN → M3 |
| L-002 | ADVERSARY@M0 | abuse | Legacy `/api/event` unbounded/unauthenticated — spam + storage exhaustion vector | OPEN → M3 |
| L-003 | ADVERSARY@M0 | idempotency | Legacy webhook relies solely on `ON CONFLICT`; replay of a *modified* payload with same session id silently ignored rather than flagged | OPEN → M3 |
| L-004 | ADVERSARY@M0 | secrets | `.env` secrets with no rotation/scoping story; webhook secret optional-empty default | OPEN → M3 |
| L-005 | THE DAUGHTER@M0 | trust-UX | Post-purchase intake demands mother's phone number before any trust sequence | OPEN → M6 |
| L-006 | parity-gate@M2 | schema-drift | ORM created_at lacked timezone=True; audit_log.id Integer vs bigserial | FIXED → regression = check_schema_parity.py in ci.sh |
| L-007 | ADVERSARY@M2 | infra | CREATE ROLE inside migration would half-apply RLS on clusters without CREATEROLE | FIXED → guard in 0007 + db_bootstrap.sql |

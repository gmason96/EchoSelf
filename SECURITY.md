# SECURITY.md — OWASP Top-10 (2021) pass, with evidence

| # | Category | Stance | Evidence |
|---|---|---|---|
| A01 | Broken access control | RLS at the database + role matrix + share-scope ranks + zombie-session kill; staff surface isolated | `pytest -m tenancy`, share-matrix test, `test_console_is_staff_only`, `test_prod_app_has_no_test_routes` |
| A02 | Cryptographic failures | Recordings Fernet/KMS at rest (raw-bytes test), argon2id passwords, sha256-hashed magic-link tokens, signed httponly cookies, HMAC-verified webhooks | golden-path raw-disk assertion; `test_bad_webhook_signature_rejected`; auth service |
| A03 | Injection | SQLAlchemy bound params everywhere; the two f-string SQL sites (deletion sweep, parity check) interpolate only a hardcoded table-name allowlist (`TENANT_TABLES`), never input | ruff S608 audited per-site; sweep code review |
| A04 | Insecure design | Consent/state-machine/refund invariants enforced in DB + domain layer, not UI; QA gate before family delivery | DoD consent + scheduling + artifacts sections |
| A05 | Security misconfiguration | Test-only routes mounted only when env=test (proven); secure cookie flags in prod; S3 public-access-block + versioning in IaC; fail-loud RLS bootstrap guard | `test_prod_app_has_no_test_routes`; terraform |
| A06 | Vulnerable components | `pip-audit` + `pnpm audit` in `./ci.sh audit`; findings reviewed at gate (see below) | gauntlet output |
| A07 | Auth failures | Single-use, 30-min, hashed magic links (double-redeem guarded client-side, L-015); constant-ish-time staff login; auth rate limit 10/min tested; no user enumeration | `test_magic_link_is_single_use`, `test_request_link_never_enumerates`, `test_auth_rate_limit_engages` |
| A08 | Software/data integrity | Webhook divergent-replay flagging; append-only consent/audit (DB triggers); generated artifacts drift-checked (SM mirror, OpenAPI, schema parity) | replay-storm chaos drill; `./ci.sh openapi-check` |
| A09 | Logging/monitoring failures | Structured JSON logs w/ request ids, Prometheus metrics, Grafana dashboard, audit log on sensitive reads | `./ci.sh obs-check`; trust tests |
| A10 | SSRF | No user-supplied URLs are fetched anywhere; outbound calls go only to fixed providers (Stripe/Twilio) via adapters | provider surface review |

Rate limiting: auth 10/min, public 120/min, export 6/min — process-local
(single-instance launch topology, DECISION_LOG D10); move to a shared store
before scaling out.

Dependency audit status (2026-08-22): `pip-audit` and `pnpm audit --prod`
both CLEAN after remediation — react-router upgraded 6→7.18 (two moderate
CVEs; E2E re-run green), idna/urllib3/pyjwt/setuptools/wheel/httplib2
upgraded past their advisories (stale user-site duplicates removed). No
findings waived.

Secrets: no live keys in source (grepped in `./ci.sh audit`); dev defaults
clearly marked; prod secrets are env-injected (App Runner/RDS); L-004's
rotation story: single `CONTINUITY_SECRET_KEY` rotation invalidates sessions
and links (acceptable — users re-request links), Stripe/Twilio rotate at the
provider.

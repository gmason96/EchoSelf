# GO_NO_GO.md — launch recommendation

*Every line below carries THE SKEPTIC's countersign: ✓ = independently
re-verified against code, test output, or the 2026-08-22 LRR gauntlet log;
no line ships on the builder's word alone.*

## Recommendation

**CONDITIONAL GO.** The system is engineering-ready for a concierge-scale
launch (tens of families). Launch is blocked on exactly four human gates —
none of them code:

1. **Counsel review** of OPEN_QUESTIONS_FOR_COUNSEL.md (Q1–Q10), including
   ToS/Privacy Policy drafting. *This is the hard gate.* ✓ (gate stated in
   COMPLIANCE.md; questions verified against actual system behavior)
2. **Operator hard-stop flips**: Stripe live keys, Twilio credentials,
   public deploy — each an explicit founder action, never Claude's. ✓
   (config defaults verified test-mode/fake; real adapters refuse to
   construct without credentials)
3. **Production voice loop**: the Twilio media-streams integration that
   drives the proven InterviewerEngine contract is deployed-environment work
   (real calls are hard-stopped here). Until it ships, fulfillment is
   CONCIERGE — the operator conducts calls per INTERVIEWER_GUIDE.md, which
   the diligence mission already validated as the launch plan. ✓
   (TwilioTelephony is a guarded skeleton; engine contract has 12 behavior
   tests the voice loop must keep)
4. **Ops secrets provisioning**: rotate `CONTINUITY_SECRET_KEY`, provision
   RDS/S3/KMS via infra/terraform (validate in a network-open CI first, D8),
   run infra/db_bootstrap.sql. ✓

## What is DONE, with proof

- Full DoD green under a fresh `./ci.sh all`: 86 backend tests on real
  Postgres, 6 E2E + 3 axe browser suites, migration/backup/chaos/load/decoy
  drills, clean dependency audits. ✓ (LRR log)
- Consent-as-architecture: audio without on-tape consent is unrepresentable
  at the database layer; revocations scrub text AND audio, including the
  request itself. ✓ (trigger probes + golden path)
- The trust promises are code with tests (DATA_PROMISE.md, 14/14 mapped). ✓
- The kill-risk machinery (completion) is the deepest-built subsystem:
  warm handoff productized, state machine exhaustively guarded, reminders
  flag-gated OFF. ✓
- Bereavement path built, DAUGHTER-reviewed twice; deletion is a verified
  sweep with a receipt. ✓

## Residual risk register (owner: founder, review weekly)

| # | Risk | Exposure | Mitigation stance |
|---|---|---|---|
| R1 | Counsel finds the consent flow insufficient in some state | Launch delay / call-script change | Flow is parameterized; consent copy is one function (`consent_ask_text`) ✓ |
| R2 | Process promise #11 (48h scheduling / 7-day first call) — code can't enforce it | Trust damage if missed | Ops console surfaces it; single-operator cadence per RUNBOOK; keep families ≤ concierge capacity ✓ |
| R3 | Burst traffic: steady-state p95 12–34ms, but phase-locked bursts showed ~420ms (L-017) | Slow pages under spikes; no data risk | Single-instance launch is fine at concierge scale; add burst profile + autoscale before any marketing spike ✓ |
| R4 | Rate limits are process-local (D10) | Weakens under horizontal scale | Move to shared store before scaling out; documented in SECURITY.md ✓ |
| R5 | Voice-loop quality (latency, barge-in) unproven against real elders | Completion-rate regression vs concierge | Engine behavior contract + call-sim personas are the regression harness; roll out voice per-family behind concierge fallback ✓ |
| R6 | Whisper/diarization accuracy on landline audio | Transcript QA load | quality_flag routes degraded calls; staff QA gates everything family-facing ✓ |
| R7 | Terraform never fully validated in this environment (D8) | IaC surprises at first apply | Validate+plan in network-open CI before any apply ✓ |

## First-week ops plan (launch week, concierge mode)

- **Daily (founder):** ops console twice a day — flagged-calls queue to zero,
  QA queues to zero (24h artifact promise), scorecard screenshot into the
  log; reply-to-all inboxes within the day.
- **Per purchase:** welcome + handoff within the same day (promise #11);
  session 1 scheduled inside 7 days; artifact delivered within 24h of every
  call — the QA gate makes this a two-click flow.
- **Daily (automatic):** `pg_dump` cron (backup drill is the restore
  rehearsal, already proven); reminder tick cron stays flag-OFF until
  counsel clears Q8.
- **On any refund request:** same-day, cheerful, through the policy endpoint
  (never manual amounts); reason verbatim into SCORECARD.md's qualitative log.
- **Incident posture:** `readyz` + Grafana panel checks each morning; any
  5xx spike → check request-id trail in structured logs; breach runbook
  awaits counsel Q7 before launch.
- **End of week:** re-run `./ci.sh all`; review the risk register; decide
  whether gates 1–4 have cleared for public (non-concierge) launch.

## The mission's own hard stops — honored throughout

No live keys, no real calls or sends, no public deploy, no spend. Everything
above ships dark until the founder flips the switches. ✓

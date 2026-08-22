# DATA_PROMISE.md — every public promise, mapped to the code that keeps it

Rule: the landing page (apps/web/src/pages/Landing.tsx) is the promise
surface. Every claim there maps to enforcing code AND a test. A promise with
no row here may not ship; a row with no test is a lie in progress.
SKEPTIC re-verifies this table at M10.

| # | Promise (page words) | Enforcing code | Proven by |
|---|---|---|---|
| 1 | "The recordings belong to your family. Not to us." | Tenancy: RLS policies (migration 0007) — even buggy service code cannot cross families; storyteller/buyer full scope (`services/archive.py`) | `pytest -m tenancy` (3-layer proof) |
| 2 | "Export everything, any time … free, forever, whatever happens to your account" | `services/export.py` — complete bundle in ordinary formats; NO denial code path exists (`domain/policies.py::EXPORT_ALWAYS_ALLOWED` is the absence, documented); custody status is never consulted | `test_export_bundle_is_complete_and_ordinary_formats`, `test_memorial_archive_stays_fully_accessible` |
| 3 | "Delete everything, any time. Gone means gone, within seven days." | `services/deletion.py` — 7-day undo window (`DELETION_UNDO_DAYS`), owner-scoped child-first sweep, self-verifying (fails loudly on any survivor), receipt with per-table counts | `pytest -m deletion` |
| 4 | "Never used to train AI." | No training pipeline exists; transcription runs locally (`SidecarTranscriber` / local Whisper adapter); no recording bytes leave the object store except family export/playback | Code-absence audited at M10 review; provider surface enumerated in `providers/` |
| 5 | "Never sold. Never advertised against." | No ad/analytics integrations; funnel events are first-party, pre-purchase only, never joined to tenant data (`models/commerce.py::FunnelEvent` docstring + no FK) | Schema: `funnel_events` carries no family_id (`test_tenant_tables_list_is_complete` excludes it) |
| 6 | "Stored encrypted" | `LocalEncryptedStore` (Fernet) / S3 SSE-KMS (`infra/terraform`) | `test_golden_path_full_pipeline` reads raw disk bytes: no WAV magic |
| 7 | "Every listen is logged where your family can see it" | `services/archive.py::story_audio` writes `recording.listen` audit rows (append-only table, DB-trigger immutable); family view `GET /api/family/audit` | `test_every_listen_is_audited_and_family_visible`, `test_audit_log_query_filters_by_action` |
| 8 | "Nothing is recorded without her spoken yes, asked on every single call" | Consent-as-architecture: DB trigger refuses Recording INSERT without granted consent (migration 0004); engine consent phase precedes everything; ambiguity ≠ consent | `pytest -m consent`, `pytest -m callsim` (declined/ambiguous personas), forged-insert test |
| 9 | "Anything she'd rather not keep, we erase — from the recording and the transcript both" | Revocations honored in text AND audio, including the revoke request itself; unredacted original destroyed | `test_golden_path_full_pipeline` (June gone from both, `.redacted.wav` swap) |
| 10 | "If your parent asks 'is this a robot?' they get the truth" | `HONEST_AI_ANSWER` — before consent if asked during the ask; call flagged for human follow-up | `test_robot_question_gets_the_truth`, `test_flagged_calls_surface_robot_and_quality` |
| 11 | "Scheduled within 48 hours; first call within 7 days" | Operational commitment surfaced in welcome email + ops console; not code-enforceable — flagged honestly as a PROCESS promise the operator owns (RUNBOOK cadence) | M10 GO_NO_GO residual-risk register |
| 12 | "Full refund any time before the second call … unused sessions refunded in full" | `domain/policies.py::refund_decision` — the ONLY source of refund amounts; staff cannot type a number | `test_refund_policy_unit_table`, refund flow tests |
| 13 | "No card data touches us" (implicit: Streamlined PCI) | Stripe-hosted checkout only; `extra="forbid"` on public inputs — PAN-shaped fields are a 422 | `test_no_pan_shaped_input_accepted` |
| 14 | Memorial: "nothing here will ever ask your family for money again" | `body.memorial` mutes commerce chrome; no renewal/upsell surface renders in memorial state; deletion locked to custodian | `test_memorial_archive_stays_fully_accessible`, DAUGHTER double-review (MILESTONES M6) |

Unmapped-promise check: at M10, THE SKEPTIC re-reads Landing.tsx line by line
against this table.

# COMPLIANCE.md — legal posture, engineering evidence, and what remains counsel-gated

Written by the CTO seat. **This is not legal advice, and launch is GATED on a
real attorney reviewing OPEN_QUESTIONS_FOR_COUNSEL.md** (GO_NO_GO.md carries
the gate).

## 1. US call-recording consent law — the on-tape consent is legally load-bearing

- Federal baseline (18 U.S.C. §2511) is one-party consent; **eleven-plus
  states require all-party consent** (California Penal Code §632 among the
  strictest — "confidential communication," criminal + statutory damages;
  also FL, IL, MD, MA, MT, NV*, NH, PA, WA, and CT for recording).
- **Our design satisfies the strictest reading by construction, everywhere:**
  1. Consent is asked FOR the recording, ON the recording, at the start of
     EVERY call — never carried over from a prior call or the contract
     (`consent_ask_text`, engine `consent` phase).
  2. Only an unambiguous verbal yes counts; ambiguity twice = no consent =
     nothing recorded (engine `_handle_consent`, proven by persona tests).
  3. Decline ⇒ zero bytes persist anywhere — enforced by a DATABASE trigger,
     not policy (`migration 0004`, `test_declined_consent_persists_no_audio_anywhere`).
  4. Mid-call revocation is honored in both transcript and audio, including
     the revocation request itself; the unredacted original is destroyed.
  5. The consent moment (her words, timestamp) is retained append-only and
     travels inside every export (`consent.json`) — provable years later.
- Both parties: the interviewer side consents by design (our system);
  the storyteller side per above. The BUYER is not on the call.
- Engineering cannot resolve: §632's "confidential communication" nuances,
  Nevada's Sup. Ct. all-party interpretation for in-state calls, and
  interstate conflict-of-laws (we apply strictest-state rules universally,
  which counsel should bless as sufficient). → Counsel Q1–Q3.

## 2. Consent capacity (elderly storytellers)

- Consent must be meaningful: the engine ends the interview path on
  disorientation cues in concierge practice (kit/CALL_LOGISTICS "Capacity"),
  and `robot_suspicion`/quality flags route calls to human review.
- A POA or family wish does NOT substitute for the storyteller's own on-tape
  yes anywhere in the system. → Counsel Q4 (standard for capacity screening,
  memory-care contexts).

## 3. AI disclosure

- If asked, the interviewer states plainly it is not a person, BEFORE
  consent when asked during the ask (`HONEST_AI_ANSWER`; tested).
- Some states are moving on affirmative bot-disclosure duties (beyond
  CA's B.O.T. Act commercial scope). Current build discloses on inquiry and
  in the buyer-facing FAQ; whether affirmative per-call disclosure is
  required for this use is → Counsel Q5. (Product stance if counsel says
  yes: fold disclosure into the consent ask — one sentence, already drafted.)

## 4. Data rights (state privacy law: CCPA/CPRA, VCDPA, CPA, …)

- Likely below CCPA business thresholds at launch; we honor the rights
  regardless because they're the product: **access/portability** = free
  complete export (code, tested); **deletion** = verified 7-day sweep with
  receipt (code, tested); **no sale, no sharing for ads** = no such code
  exists (DATA_PROMISE #5); **no training** on family recordings (#4).
- Audio of a person may be biometric-adjacent under BIPA (IL) — voiceprints
  are NOT extracted anywhere; we store audio as audio. → Counsel Q6.
- Data retention: kept until the family deletes; that's the product promise
  (custody). Breach-notification duties per state → runbook item, Counsel Q7.

## 5. PCI DSS

- Stripe-hosted Checkout only; card data never touches our surfaces —
  PAN-shaped input is REJECTED with 422 (`extra="forbid"`, tested).
  Posture: SAQ-A. Keys stay test-mode until the operator's hard-stop flip.

## 6. Communications (TCPA / CAN-SPAM)

- Calls are scheduled, individually expected (warm handoff + confirmed
  time), non-marketing — not autodialer cold calls. Reminder SMS ladder is
  default OFF; before enabling: prior express consent capture for SMS at
  intake. → Counsel Q8. Transactional emails carry no marketing.

## 7. Out of scope (and why)

- **HIPAA**: no covered entity, no PHI processing on behalf of one.
- **COPPA**: adults only; no child data.
- **GDPR/UK**: US-only launch; revisit before selling abroad.

## 8. Terms, refunds, promises

- The refund policy on the page is executable code (`refund_decision`);
  Terms of Service + privacy policy documents themselves are NOT drafted —
  counsel deliverable before launch (Q9), with DATA_PROMISE.md as the spec
  the documents must not contradict.

# OPEN_QUESTIONS_FOR_COUNSEL.md — what a real lawyer must answer before launch

Launch is legally gated on this review (GO_NO_GO.md). Each question is
precise; the system's current behavior is stated so counsel reviews reality,
not intentions. Artifacts to hand over: COMPLIANCE.md, DATA_PROMISE.md, a
sample export bundle (contains consent.json), and the consent-flow test output.

1. **All-party consent sufficiency.** We ask for and record verbal consent at
   the start of every call, require an unambiguous yes, and technically
   cannot persist audio without it. Does this satisfy CA Penal §632 (incl.
   "confidential communication" analysis for an expected, family-arranged
   interview call) and each other all-party state as implemented?
2. **Interstate calls.** We apply strictest-state behavior to every call
   regardless of the parties' locations. Confirm this moots conflict-of-law
   analysis, or tell us what per-state logic is required.
3. **Consent evidence retention.** Consent audio/transcript is retained
   append-only and included in family exports. Any retention or evidentiary
   formalities we're missing (e.g., disclosures about the recording's later
   uses at the moment of consent)?
4. **Capacity.** Storytellers may have cognitive decline. What screening or
   escalation standard should the interviewer (human or AI) apply before
   treating a yes as valid, and does a POA change anything? (Current stance:
   POA never substitutes; confusion ends the recorded interview.)
5. **AI disclosure.** The interviewer truthfully discloses it is not a person
   when asked (including during the consent ask) and the buyer-facing site
   says so. Must the per-call consent script affirmatively disclose AI in
   any state we'd serve (CA B.O.T. Act scope, UT AI Policy Act, etc.)?
   One-sentence disclosure copy is drafted and ready if so.
6. **BIPA/voice.** We store audio and text transcripts; we never compute
   voiceprints or use audio for identification. Confirm this stays outside
   IL BIPA / TX CUBI "biometric identifier" scope, and flag any drift risk
   (e.g., future voice-search features).
7. **Breach duties.** Given recordings + names + phones (no SSN/financial),
   which state breach-notification regimes apply to us at launch scale, and
   what should the incident runbook's notification section say?
8. **Reminder SMS.** Default OFF today. What consent capture at intake makes
   the storyteller/buyer reminder SMS ladder TCPA-safe to enable?
9. **Documents.** Draft ToS + Privacy Policy consistent with DATA_PROMISE.md
   (they may not weaken it: export-free-forever, 7-day deletion, no
   training, no sale, audit-visible listens are product commitments), plus
   the refund policy language mirroring `refund_decision`.
10. **Bereavement/custody.** On the storyteller's death, the archive
    memorializes and a custodian controls deletion/custody transfer. Any
    estate-law interaction (does the recording become estate property? does
    our custodian model need contract language with the buyer?)?

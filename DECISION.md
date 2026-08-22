# DECISION.md

## The pick

**Continuity.** We interview your aging parents by phone — real, patient, guided
conversations — and turn their stories into a private, searchable family archive
you buy as a gift and your family keeps forever.

## The three reasons, ranked

1. **It has the strongest and most schedulable payment moment on the slate, in a
   category already proven to pay.** The buyer is an adult child at a gift moment
   (birthday, Mother's Day, a diagnosis) acting on love plus preemptive grief plus
   a deadline — prepaid, calendar-driven, concierge-fulfillable in week one.
   Diligence evidence: StoryWorth built a large durable business on the *email*
   version at $99/yr; Remento's 2025 Shark Tank run and the wave of AI-phone
   entrants (Tell Mel, Storii, LifeMemoirs.ai) confirm buyers exist for exactly
   our wedge today. Time-to-first-dollar is measured in days, which the mission
   weights double.

2. **The hard part is buildable on our stack in six weeks, and it is the same
   part that differentiates.** Twilio + streaming STT + an LLM interviewer
   orchestrated in FastAPI, Postgres/pgvector archive, React UI — no mobile app,
   no fintech, no underwriting. The one genuinely hard piece (a phone-native
   interviewer with natural turn-taking and the judgment to shut up and listen)
   only became possible in ~2024-25, which is why the incumbents' cores are email
   prompts and voice memos, not conversation. Our effort lands exactly on the
   differentiation, with a graceful fallback (adaptive async voice prompts) if
   real-time quality falls short.

3. **Lowest regulatory/liability floor on the slate, and the best
   founder-market fit this machine can attest to.** No custody of money,
   credentials, or risk models — just recording-consent hygiene and careful
   handling of family data, which our local-first, exportable-archive posture
   turns into a selling point ("your father's voice belongs to your family, not
   our platform"). Half the slate carries founder-eating surfaces (Off-Season's
   underwriting, Executor's credential custody, Groundwork's insurability
   advice); this carries none. And the operator's repo is literally named
   *EchoSelf* — thin evidence, but every signal on this machine points at
   personal-memory custody, not marketplaces or fintech.

## Nearest runners-up, and the fact that eliminated each

- **Second Opinion (42/50).** Eliminated by a data fact: the audit is only worth
  $79 if it is *right*, and defensible regional cost benchmarks are licensed,
  patchy, and unverifiable within our budget — while the undifferentiated version
  of the product ("paste your quote into your assistant, is this fair?") is
  already free. Every sale is also a one-shot stranger in a transaction moment —
  no archive, no custody, no compounding asset — so we would pay CAC forever on
  a moat of 2.
- **Executor (34/50).** Eliminated by a payer-timing fact: the person in enough
  pain to pay (the bereaved executor) is a one-time buyer who cannot generate the
  model's annual custody fee, and the custody-fee buyer is the pre-need planner
  who demonstrably does not convert — roughly two-thirds of US adults never even
  execute a will. Plus the scoped-out version that avoids credential custody
  avoids most of the value, and the version with custody is founder-eating.

## Pre-mortem (12 months later, it failed)

We sold gift packages briskly through two holiday cycles, but the parents didn't
pick up the phone: session-one completion was fine, session-four completion
collapsed under 40%, and empty archives generated refunds instead of custody
renewals. Our AI interviewer was good, but "good" wasn't the constraint —
scheduling, hearing loss, landline audio quality, and adult children who bought
absolution rather than follow-through were. CAC climbed because StoryWorth and
Remento own the gift-moment ad inventory and we were the third result for every
query we could afford. We spent our six build weeks polishing real-time
turn-taking when the completion data was telling us to build a scheduling-and-
family-nagging machine instead. We knew the kill risk was completion, measured it
in week one, and built anyway when the number came back at 55% — the post-mortem
is that we treated a yellow light as green.

## Week-1 revenue experiment (before any build)

**Offer:** "The Interview — four guided phone conversations with your mom or dad,
recordings + transcript + a private family archive. $149 founding price." Landing
page with live Stripe checkout. Fulfillment is concierge: operator-scheduled
calls, AI-assisted question plans, no product code.

**Distribution:** posts in caregiver, genealogy, and eldercare communities +
~$200 of search/social ads on "gifts for aging parents" and "StoryWorth
alternative." Total spend ≤ $400.

**Greenlight numbers (both required, 14 days):**
- **≥ 5 paid checkouts** at $149 (dollars prove the buyer), and
- **≥ 60% of purchased parents complete session 1 AND ≥ 3 of 5 families reach
  session 2 on schedule** (completion proves the user — this is the kill-risk
  gauge, and it, not revenue, is the number that authorizes the build).

Fewer than 5 sales → the wedge or channel is wrong; iterate the offer, don't
build. Sales fine but completion under 50% → pivot the build target to
scheduling/completion machinery before interviewer polish.

## What happens when everyone has capable agents

**Bigger, with a squeezed middle.** The *capability* commoditizes — any assistant
will interview grandma for free, which takes the DIY-tolerant segment off the
table and cuts our COGS at the same time. What doesn't commoditize is what we
actually sell: the ritual (a scheduled season of conversations a family commits
to), the finished heirloom, and long-horizon custody of a dead parent's voice —
families outsource weddings and funerals to professionals despite owning cameras.
Capable agents then make the archive side *more* valuable: a searchable,
queryable record ("ask Dad how he proposed") is worth more in a world where every
family has an agent to query it — provided we hold the archive in an open,
exportable, local-first format families trust. Strategy consequence: own the gift
moment and the custody, sell the finished outcome rather than the tool, and never
compete on interviewer capability alone.

---

*Hard stop honored: no build begins until the operator signs off on this
document. The build prompt is a separate mission with its own budget.*

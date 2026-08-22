# Startup Selection — Phase 1 Diligence & Phase 2 Scoring

Mission: pick ONE of the fixed slate of 10. Optimizing for a real business we can
start charging for (time-to-first-dollar and wedge clarity weighted double).
Stack constraint: FastAPI / Postgres / React web, AWS-shaped, local-first, 6 weeks
of agent build time. Date of record: 2026-08-22.

---

## 1. Executor — digital estate inventory + unwinding playbook

**Who pays, when, emotional state.** Two different buyers hide in this one product.
(a) The pre-need planner: healthy, calm, infinitely deferrable — the same person who
hasn't written a will (roughly two-thirds of US adults haven't). (b) The bereaved
executor: grieving, overwhelmed, facing 40+ accounts, deadlines from banks and
courts. Buyer (b) pays immediately and gratefully; buyer (a) is where the
"setup + annual custody fee" model points, and buyer (a) famously does not convert.
The revenue model and the pain are attached to different people.

**Wedge.** Real: a $149 "digital unwind" concierge kit for a bereaved executor —
account inventory worksheet, per-institution closure playbooks (Meta memorialization,
Google Inactive Account, banks, airlines), letter templates. One person pays in
week one.

**Kill risk #1.** The payer-in-pain is a one-time transactional buyer, which kills
the recurring custody fee; the recurring-fee buyer procrastinates forever.
*Experiment (<2wk, <$500):* landing page with live Stripe checkout — "Settle a loved
one's digital accounts. $149, done in 14 days" — $300 of search ads on "close
deceased parent's Facebook/email account". Count checkouts, fulfill concierge.

**Buildability (6 wk).** 3/5. Inventory CRUD + playbook engine is easy. Hardest
piece: credential custody done responsibly — vault crypto, death verification,
dead-man-switch release. If we hold secrets, that's the whole build and the whole
risk.

**Regulatory/liability.** Manageable *only* if we never hold credentials (metadata +
playbooks + document vault). RUFADAA (adopted in nearly all US states) actually
helps a court-appointed fiduciary. Holding passwords of the deceased: CFAA/ToS
exposure, state probate variance, breach liability on the worst possible data —
that version is founder-eating. Scoped version: manageable.

**2028 test.** More true: first fully-digital generation dying at scale; passkeys
make posthumous access harder every year. Faster agent era: agents can *execute*
the unwinding (helps us), but platform-native legacy tools (Apple/Google legacy
contacts) commoditize the inventory half.

---

## 2. Provenance — sign media at capture, prove human-made/unaltered

**Who pays, when, emotional state.** B2B API buyers — newsrooms, insurers,
marketplaces — in procurement mode: calm, committee-driven, 6-month cycles. Nobody
on this slate pays colder.

**Wedge.** **Cannot name one.** That is the finding. No individual pays in week one
for signed pixels; the smallest sellable unit is an enterprise integration.

**Kill risk #1.** Commoditization by C2PA/Content Credentials — Adobe, Sony, Leica,
Nikon, Google, OpenAI are shipping the standard into cameras, OSes, and browsers;
Truepic already sells the insurance-verification version. Also epistemics: without
hardware-rooted attestation (secure enclave, not a web stack) "human-made" can't be
proven — the analog hole (photograph a screen) defeats software-only signing.
*Experiment:* 10 cold calls to claims managers at regional insurers: "would you pay
per verified claim photo today, and what do you use now?"

**Buildability (6 wk).** 2/5. Signing/timestamping API is a weekend. The part that
makes it trustworthy (mobile secure-enclave capture attestation) is not buildable
on FastAPI/React web at all.

**Regulatory/liability.** Manageable, but note E&O exposure if we certify
"unaltered" and it isn't.

**2028 test.** More true: synthetic media is the default assumption by 2028.
Faster agent era: demand explodes AND the standard gets baked into every platform —
**this is the slate's clearest commoditization casualty.** Verification becomes a
browser feature, not a startup.

---

## 3. Proxy — agent negotiates recurring bills; 25% of verified savings

**Who pays, when, emotional state.** Consumer at renewal/rate-hike moment: annoyed,
feels cheated, zero-risk offer ("pay only if I save you money"). Great psychology —
but cash arrives only after negotiation succeeds and savings are *verified*, so
first dollar is structurally weeks-to-months out even when the funnel works.

**Wedge.** Crystal clear: "Forward me your internet bill. I'll get it lowered.
Keep 75% of the savings." Fully concierge-able week one by a human on a phone.

**Kill risk #1.** Unit economics + incumbent squeeze. Rocket Money already does this
at scale, charges 35–60% of first-year savings, and averages ~$105 saved per bill —
at 25% our take is ~$26–50 per successful negotiation that costs 30–60 minutes of
phone time behind account-holder verification walls (carriers increasingly refuse
third-party callers). Voice-agent automation is exactly what carriers are hardening
against. *Experiment:* concierge 10 real bills sourced from Reddit/local groups,
attempt the negotiations ourselves, measure win rate, minutes per call, and
verification blockers. Real price, <$100 spend, 2 weeks.

**Buildability (6 wk).** 2/5 for the real product. Intake + savings tracking is
easy web; the business is telephony/voice automation and bill parsing — off-stack.

**Regulatory/liability.** Manageable: written authorization to act on accounts,
clean savings verification to avoid fee disputes, state telemarketing rules mostly
inapplicable.

**2028 test.** More true: subscription sprawl worsens. Faster agent era: **worse
for us** — bill negotiation is the demo-reel use case for every native assistant
(Apple, Google, banks). Second-clearest commoditization casualty.

---

## 4. Second Opinion — line-item audit of contractor/medical/repair quotes

**Who pays, when, emotional state.** Homeowner holding a $22k roof quote with a
"price good till Friday," or a patient staring at a surprise bill: anxious,
suspicious, deadline-pressed, and anchored against a five-figure mistake — a $79
report is an easy yes. Best pure payment psychology on the slate alongside
Continuity.

**Wedge.** Crystal clear: "Upload your contractor quote. $79. Within 24h: what's
fair, what's padded, the three questions to ask, and a counter-script." Concierge
day one (operator + LLM extraction + benchmark lookups). Start contractor-only;
medical billing (CPT codes, advocacy rules) is phase 2.

**Kill risk #1.** Benchmark integrity — the audit must be *right*. Regional cost
data (RSMeans-class, permit data, insurer claim costs) is licensed, patchy, and
stale; a confident wrong verdict destroys the product and invites liability. Close
second: no recurrence — every sale is a stranger in a transaction moment we'll
never see again, so CAC is paid every time. *Experiment:* fake-door with live
checkout + $300 of ads on "roof replacement quote too high" / "is my contractor
quote fair"; fulfill by hand; measure conversion AND have two contractors grade our
first five audits for accuracy.

**Buildability (6 wk).** 4/5. Upload → LLM line-item extraction → Postgres
benchmark tables → report gen is squarely our stack. Hardest piece is not code:
acquiring benchmark data that's defensibly right per region.

**Regulatory/liability.** Manageable: it's an informational opinion, not licensed
advice; disclaimers + no custody of anything. Medical adds state-level billing
advocacy wrinkles — another reason to start with contractors.

**2028 test.** More true: price opacity up, climate-driven repair volume up, LLMs
make extraction free. Faster agent era: "paste your quote into your assistant" is
free and *good enough* for most people — without a proprietary, compounding
benchmark dataset this commoditizes to zero. The moat is the dataset we don't
yet have.

---

## 5. Habitat — living home record, conveyed at sale

**Who pays, when, emotional state.** The value moment (sale/purchase, transactional
urgency) and the work moment (years of logging appliances and service visits, zero
urgency) are separated by a decade. Carfax works because third parties feed it
automatically; here the owner is the data-entry clerk.

**Wedge.** Weak but nameable: a $149 "move-in package" for a new buyer — we compile
appliances, serials, warranty registrations, manuals, paint codes from photos + the
inspection report. Standalone value, no network needed.

**Kill risk #1.** Record decay: nobody maintains it between transactions, so at
sale there's nothing to convey and no Carfax premium. *Experiment:* offer the $149
move-in compile to 10 recent buyers via realtor contacts and buyer Facebook groups;
measure conversion and whether anyone opens the record again in week 3.

**Buildability (6 wk).** 4/5. Document CRUD + parsing inspection PDFs. Hardest:
auto-ingest quality.

**Regulatory/liability.** None-to-manageable (dispatch adds light contractor
liability).

**2028 test.** More true — and this one *benefits* from fast agents: appliances
self-report and an agent can maintain the record, dissolving the chore. But the
same force lets Angi/realtor CRMs/insurers bolt it on as a feature. Slow-burn
compounding asset; wrong shape for "charge this month."

---

## 6. Attention Ledger — weekly ledger of what feeds fed your kid

**Who pays, when, emotional state.** A frightened parent after a news cycle or an
incident — real fear, subscription pricing. But guilt-driven subscriptions churn
the moment the fear fades, and the buyer (parent) is not the user (family peace).

**Wedge.** **Effectively blocked.** The differentiated product (what *content*, not
what apps) requires feed-level data that iOS/Android/TikTok/YouTube do not expose
to third parties. What we *can* build on a web stack (screen-time summaries via
family-account scraping) is commodity Bark/Qustodio/Apple territory. Narrow partial
wedge: YouTube-only ledgers via a shared family account — thin.

**Kill risk #1.** Platform data access, permanently, plus COPPA. *Experiment:*
concierge 10 families who share the kid's YouTube account; hand-produce two weekly
ledgers; ask for $15/mo at week 2 and watch what happens.

**Buildability (6 wk).** 1/5 for the real thing — on-device/MDM mobile work,
not our stack.

**Regulatory/liability.** Founder-eating-adjacent: processing minors' behavioral
data as a solo founder under COPPA and the spreading state minor-safety laws is a
compliance program, not a feature.

**2028 test.** More true: AI companions + feeds make the anxiety structural, and
legislation mandates parental visibility. Faster agent era: that same legislation
forces *platforms* to ship native parent dashboards — commoditized from above.

---

## 7. Threshold — permissions, caps, audit for household agents

**Who pays, when, emotional state.** An early-adopter household after an agent
overspend scare — but in August 2026 the population of households giving agents
spending authority is hobbyist-sized. Prudence products sell after the scare
becomes common knowledge; we'd be selling seatbelts before the cars ship.

**Wedge.** Conceptually yes (a capped virtual card + policy proxy for agent tool
calls), practically no: the card half is a fintech build (issuing, KYC) and the
policy half has no standard rail to intercept yet — every agent vendor logs and
authorizes differently. Can't name a week-one *payer*, only week-one waitlisters.

**Kill risk #1.** Too early, then absorbed: by the time the market exists, agent
vendors and OSes ship permissions natively — this wants to be a platform feature.
*Experiment:* fake-door "give your AI a budget" page with a $29 paid pre-order +
10 cold DMs to people publicly running agentic checkout; count actual dollars.

**Buildability (6 wk).** 3/5 — an MCP-style policy/audit proxy in FastAPI is
genuinely buildable; the buyers aren't there.

**Regulatory/liability.** Manageable (fintech drag if we issue cards).

**2028 test.** The MOST 2028-true item on the slate — its market is created by the
agent era, and a faster era is pure demand upside. That is exactly why it's the
upside-tail candidate and exactly why it fails a "charge this quarter" mission.

---

## 8. Off-Season — insurance-first peer rental of RV/boat/gear

**Who pays, when, emotional state.** Renter at booking (vacation excitement,
transactional); owner accepts a take rate. Normal marketplace psychology — nothing
special, and the moment already belongs to incumbents.

**Wedge.** A local single-category concierge (one marina, one ski town) — but even
that requires episodic-rental coverage before dollar one, because "insurance-first"
is the premise.

**Kill risk #1.** Insurance is not a feature we can have. Outdoorsy/RVshare/
Boatsetter each took years and capital to build $1M-liability programs (Outdoorsy
built an entire MGA, Roamly). A solo founder gets no carrier program in weeks; one
totaled boat uninsured is company-ending; earning "underwriting margin" means MGA
licensing — state insurance regulation, capital requirements. *Experiment:* 10
calls — 5 to specialty P&C brokers ("what would an episodic rental program cost
me?"), 5 to RV/boat owners ("would you list with a no-name startup over
Outdoorsy?"). The broker calls will end this in a week.

**Buildability (6 wk).** Marketplace CRUD 4/5; the actual business (underwriting)
0/5 on any stack we have.

**Regulatory/liability.** **Founder-eating.** Flagged for extra scrutiny and it
fails the scrutiny: P2P liability + state insurance licensing + capital we don't
have.

**2028 test.** More true (asset costs up, ownership rates down). Faster agent era:
mildly worse — agents cross-search all marketplaces, compressing take rates.
Also the weakest founder-market fit on the slate: nothing about this operator's
machine suggests two-sided marketplaces or insurance.

---

## 9. Continuity — structured interviews + searchable archive of aging parents

**Who pays, when, emotional state.** An adult child (typically 40–60) at a gift
moment — Mother's Day, an 80th birthday, or a diagnosis: love plus *preemptive
grief* plus a deadline ("while we still can"). It is a prepaid, calendar-scheduled,
guilt-reinforced purchase — the strongest and most predictable payment moment on
the slate. The custody fee then attaches to an asset (the archive) that a family
will not let lapse.

**Wedge.** Crystal clear and proven: "$149 — four guided phone conversations with
your dad, conducted by a patient interviewer that actually listens; you get the
recordings, transcript, and a private searchable family archive." StoryWorth built
a large business on the email-prompt version of this at $99/yr; Remento (Shark
Tank 2025, Cuban deal) proved the voice version; Tell Mel, Storii, LifeMemoirs.ai
prove the AI-phone-call wedge specifically has buyers *today*. One person pays in
week one; fulfillment can be concierge from day one.

**Kill risk #1.** The buyer isn't the user: the gift is bought, the parent doesn't
answer the phone, completion craters after session two, refunds follow — this is
StoryWorth's documented failure mode and it would kill the custody fee (empty
archives renew nothing). Secondary: CAC in a category where StoryWorth owns the
gift-moment ad inventory. *Experiment:* sell 5 packages at $149 via landing page +
caregiver/genealogy communities + $200 of "gifts for aging parents" ads, fulfill by
concierge phone calls, and measure the number that matters: **parent completion of
sessions 1→4**, not purchases.

**Buildability (6 wk).** 4/5 and unusually well-shaped for the stack: Twilio
telephony + streaming STT + LLM interviewer orchestration in FastAPI; Postgres +
pgvector for the searchable archive; React archive UI; local-first/exportable
custody as the trust story. Hardest piece: a phone-native interviewer with natural
turn-taking and emotional attunement (latency, barge-in, knowing when to be
silent). Hard, but it's the *differentiating* hard thing, it's 2024-25-vintage
possible, and there's a graceful fallback (async voice-memo prompts with adaptive
follow-ups).

**Regulatory/liability.** Lowest on the slate: call-recording consent (get recorded
verbal consent every session — handles two-party-consent states), privacy hygiene
for family data, and genuine care around capacity/consent for cognitively declining
elders. No custody of money, credentials, or risk models. None-to-manageable.

**2028 test.** More true: the US enters its peak-mortality decade (boomer die-off
runs through the 2030s), families are dispersed, and natural voice AI only crossed
the usability threshold in ~2024-25 — this product was impossible in 2020.
Faster agent era: capability commoditizes (any assistant can interview grandma —
this squeezes DIY-adjacent buyers) but our COGS drop with it, and the durable
product is not the interview — it's the ritual, the finished heirloom, and the
custody of a dead parent's voice. Families outsource weddings and funerals to
professionals despite owning cameras; same shape.

---

## 10. Groundwork — parcel-level climate risk + costed retrofit plan

**Who pays, when, emotional state.** A buyer in a diligence window, or an owner who
just got a non-renewal letter from their insurer — genuinely hot, deadline-driven
fear, and the insurance crisis (FL/CA/CO/TX) makes it hotter every year.

**Wedge.** Nameable: "$99 — the retrofit plan for your address: what to do, in what
order, what it costs, what it saves on premiums." An insurance-shocked owner pays
week one.

**Kill risk #1.** The free-risk-score problem plus model liability. First Street's
parcel-level flood/fire/wind/heat scores are already free on Zillow and Redfin — the
*risk* half is commoditized before we start. The differentiated half (costed plan →
premium savings) rests on insurer-specific mitigation programs (Fortified roof
credits, California Safer from Wildfires) that vary by carrier and change without
notice; tell an owner $14k of work will keep them insurable, be wrong, and that's
E&O-grade, founder-scrutiny liability — flagged, not hand-waved. *Experiment:*
$99 concierge reports for 10 owners in one metro sourced from insurance-crisis
Facebook/Nextdoor groups; simultaneously call 5 independent insurance agents:
"which mitigation actually moves premiums here?" If the agents can't name stable
credits, the value prop is sand.

**Buildability (6 wk).** 3/5: FEMA NFHL + USFS + First Street API + report gen is
fine; defensible *cost* and *premium-delta* numbers are a data problem money and
six weeks don't solve.

**Regulatory/liability.** Manageable-to-founder-eating: risk-model liability +
implied insurability advice; needs E&O insurance and lawyered disclaimers from
day one.

**2028 test.** More true: non-renewals and disclosure laws accelerate. Faster agent
era: worse — assistants synthesize the free public data instantly; defense would be
contractor network + insurer relationships, i.e., a services business we'd have to
earn city by city.

---

# Phase 2 — Scoring

Scale 1–5. **Wedge clarity and time-to-first-dollar count double.**
Max score = 50. Reg drag is inverted (5 = no drag). FMF = founder-market fit given
this machine: a repo named *EchoSelf*, a local-first preference, a solo-operator +
agent build model — thin evidence, weighted accordingly, pointing at
personal-data custody businesses over marketplaces/fintech.

| # | Candidate | Pain@pay | Wedge ×2 | Monetization | TTFD ×2 | Build 6wk | Moat m12 | Reg (inv) | FMF | **Total /50** |
|---|---|---|---|---|---|---|---|---|---|---|
| 9 | **Continuity** | 4 | 5 (10) | 4 | 5 (10) | 4 | 3 | 5 | 5 | **45** |
| 4 | **Second Opinion** | 5 | 5 (10) | 4 | 5 (10) | 4 | 2 | 4 | 3 | **42** |
| 1 | Executor | 5 | 4 (8) | 3 | 3 (6) | 3 | 3 | 2 | 4 | **34** |
| 3 | Proxy | 4 | 5 (10) | 5 | 2 (4) | 2 | 2 | 3 | 3 | **33** |
| 10 | Groundwork | 4 | 4 (8) | 3 | 3 (6) | 3 | 3 | 2 | 3 | **32** |
| 5 | Habitat | 2 | 2 (4) | 3 | 2 (4) | 4 | 4 | 4 | 3 | **28** |
| 7 | Threshold | 2 | 2 (4) | 3 | 1 (2) | 3 | 3 | 3 | 4 | **24** |
| 8 | Off-Season | 3 | 2 (4) | 4 | 2 (4) | 2 | 3 | 1 | 1 | **22** |
| 6 | Attention Ledger | 4 | 2 (4) | 3 | 2 (4) | 1 | 2 | 1 | 2 | **21** |
| 2 | Provenance | 2 | 1 (2) | 3 | 1 (2) | 2 | 2 | 3 | 2 | **18** |

**Would I veto the top scorer?** No — matrix and judgment agree, and here is why
that isn't complacency: the matrix's doubled criteria (wedge, first dollar) are the
mission's stated objective, and Continuity's two real weaknesses — a crowded
category and a moat of only 3 — are exactly the things the $500 pre-build
experiment prices in before we commit code. Its kill risk (parent completion) is
testable in two weeks; the runner-up's kill risk (benchmark data integrity) takes
months and licensing money to even measure. A veto would need a risk the matrix
can't see; Continuity's risks are all visible and cheap to test. The candidate I
*would* have vetoed had it topped the matrix is Proxy — perfect wedge and perfect
monetization alignment scores mask economics (25% of ~$105 average savings against
30–60 minutes of verification-walled phone time) that no score column carries.

**Mid-scorer with the largest upside tail: Threshold (24).** If households actually
delegate spending to agents at scale, permissions/caps/audit for the household is
plausibly the largest business on this slate — demand created, not just helped, by
the agent era, and adjacent to this operator's evident interests. Evidence that
would flip me: (a) agentic checkout GMV becoming a reported line at a major
payments company, (b) a mainstream news cycle about an agent overspending a family's
money, or (c) an authorization/logging standard for consumer agents that a small
player can instrument. Any two of those and Threshold jumps the queue.

**Commoditization casualty, named:** Provenance — verification is becoming a
C2PA-shaped platform/browser feature. Proxy is the second casualty (native
assistants). Threshold and Habitat *strengthen* with better agents; Continuity's
capability commoditizes but its custody/ritual value doesn't.

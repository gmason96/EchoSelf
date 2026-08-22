# SCHEDULING_TEMPLATES.md — every message, purchase → session 4

Per the pre-mortem, the #1 completion lever is the **warm handoff**: the parent
must hear about this from their own child, in their child's voice, before we
ever dial. Everything else here exists to protect that.

Placeholders: `[PARENT]`, `[BUYER]`, `[INTERVIEWER]` (operator), `[DAY/TIME]`.

---

## 1. To the buyer, within 48h of purchase (email)

**Subject: [PARENT]'s interviews — two small things and we're off**

Hi [BUYER] — thank you for trusting us with this.

Two things and then it's all on us:

1. **Send your [mom/dad] the note below** (text it, or better, say it on the
phone). This matters more than anything we do: the first call should feel like
something *you* set up, not a stranger calling.
2. **Reply with 2–3 windows** that usually work for [PARENT] — you said
[BEST_TIMES] on the form; confirm or correct.

First call happens within 7 days. After every session you'll get a short
highlight within a day. And the standing promise: full refund any time before
session 2, no questions.

— [INTERVIEWER]

## 2. The warm handoff — what the buyer sends their parent

**Text/spoken version (recommended — keep it this short):**

> Mom — your [birthday/Mother's Day] present is a person. His name is
> [INTERVIEWER], and I've hired him to call you a few times and get your
> stories down — the icebox, the move, Dad, all of it — so we have them in
> your own voice, forever. It's just a phone call, nothing to prepare.
> He'll call [DAY/TIME]. Please pick up — this is the thing I want most.

**Longer email version** (for families who write): same content plus one
sentence of *why now* ("I realized at Christmas I don't know how you and Dad
actually met") and one reassurance ("you can skip anything, and you can hear
everything before anyone else does" — note: only promise parent pre-listening
if the buyer wants that; ask).

**If the parent is reluctant**, the buyer says (coach them on this, verbatim):
> "Do the first one for me. If you hate it, that's the end of it."
One call as a favor converts; a debate about four calls doesn't.

## 3. Day-before reminder (to the parent, via the buyer — text)

> Reminder: [INTERVIEWER] calls you tomorrow at [TIME]. Have your coffee,
> pick up the phone, and tell him the good stuff. Love you.

(We never remind the parent directly before session 1; from session 2 on, the
interviewer scheduled it live on the call, so reminders can come from us:
"Hi [PARENT], it's [INTERVIEWER] — looking forward to Chicago stories tomorrow
at [TIME].")

## 4. No-answer protocol

- Ring once, wait 10 minutes, ring once more. **Never more than two attempts** —
  three missed calls from an unknown number reads as harassment to a
  79-year-old.
- Then to the buyer, same hour: "We missed each other — no problem at all,
  happens constantly. Can you check in with [PARENT] and give me two new
  windows?" Warm, zero guilt. Log a `no_show` row (RUNBOOK.md).
- Two no-shows → phone call (not email) with the buyer: is this scheduling, or
  is this reluctance? If reluctance: offer the "one call as a favor" framing,
  or the refund, plainly. **We'd rather refund than chase** — chased parents
  produce dead tape, and honest refunds produce referrals.

## 5. After each session (to the buyer, with the artifact, within 24h)

**Subject: [PARENT], 90 seconds you're going to save forever**

[BUYER] — session [N] done. She was wonderful — nervous for about four minutes
and then she talked about [teaser detail] and forgot I existed.

Attached: a short highlight and the session transcript. Play the clip for
someone in the family this week — it gets better shared.

Session [N+1] is already set with her: [DAY/TIME]. Nothing needed from you.

— [INTERVIEWER]

*(Ask for nothing in this email. It's a gift, not a nudge; the scheduling is
already handled on-call. Delight does the retention work.)*

## 6. After session 4 (to the buyer)

Deliver the full archive (all audio, transcripts, highlights) + how to download
everything + the promise restated (yours, exportable, deletable, never trained
on). Then one question only: *"What almost stopped you from buying this?"* —
that answer goes verbatim into SCORECARD.md's qualitative log. If they're glad:
ask permission to quote them, and whether anyone else in the family has a
parent who should do this. That's the referral engine, and it's the only one
we have.

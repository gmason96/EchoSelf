# SCORECARD.md — the gates, frozen before launch

Written before the first dollar so we cannot negotiate with the data later.
**Yellow is red.** 55% does not round to 60%. 4 sales is not "basically 5."

## Clock

- **Day 0** = the day the page goes live and the first placement/ad runs.
  Day 0 date: `____________` (operator writes this in on launch day).
- **Selling window:** Day 0 → Day 14 (purchases counted in this window only).
- **Fulfillment window:** through Day 28 (sessions need time to happen).
- **Measurement date:** Day 28. One reading. The numbers that exist at
  Day 28 are the numbers.

## The three gates (ALL must pass → build mission exists)

| # | Gate | Formula | Threshold |
|---|------|---------|-----------|
| G1 | Demand | `count(purchases)` at full price ($149) in Days 0–14, excluding the operator's own test order and any discounted/free friend deals | **≥ 5** |
| G2 | Session-1 completion | `families with session 1 completed by Day 28 ÷ families that completed intake by Day 14` | **≥ 60%** |
| G3 | Session-2 momentum | `count(families with session 2 completed by Day 28, on the schedule agreed at end of session 1)` | **≥ 3** |

Notes, decided now:
- A refund before session 2 counts **against** G2/G3 (the family stays in the
  denominator). Refunds are the kill-risk speaking; they don't get amnesty.
- "On schedule" for G3 = session 2 happened within 4 days of the date set at
  the end of session 1. One buyer-initiated reschedule is fine if it still
  lands by Day 28.
- If G1 passes late in the window and sessions physically can't fit by Day 28,
  extend fulfillment (not selling) by up to 7 days — schedule physics, not
  performance, may move a date. Nothing else may.

## Live computation

`GET /api/scorecard` on the storefront computes G1–G3 from the database.
Equivalent SQL (run: `docker compose exec db psql -U continuity`):

```sql
-- G1
SELECT count(*) FROM purchases;              -- manually exclude test/friend orders
-- G2
SELECT count(DISTINCT s.intake_id)::float / NULLIF((SELECT count(*) FROM intakes),0)
FROM sessions s WHERE s.n=1 AND s.status='completed';
-- G3
SELECT count(DISTINCT intake_id) FROM sessions WHERE n=2 AND status='completed';
-- Funnel by source
SELECT utm_source, type, count(*) FROM events GROUP BY 1,2 ORDER BY 1,2;
```

## Outcomes (decided now, not at Day 28)

- **All three gates pass** → greenlight; the build mission gets scoped, and its
  week 1 targets the biggest completion friction observed (see below), not the
  shiniest feature.
- **G1 fails (<5 sales)** → the wedge, price, or channel is wrong. No build.
  Rework the offer using the objection log; run a second $200 window at most
  once before rethinking the pick.
- **G1 passes, G2/G3 fail** → the pre-mortem happened in miniature and we
  caught it for under $500. No interviewer bot gets built. Either solve
  completion by hand until the numbers clear a re-run window, or stop.
- **Near-miss temptation** (e.g., 5 sales / 55% / 3 families): red. Re-run a
  second window if the qualitative log suggests a fixable cause; do not build.

## Qualitative log — the real product spec

Append to the table below *the same day it happens*. Verbatim beats summary.

| Date | Source (venue/call/email) | Type | Exact words |
|------|---------------------------|------|-------------|
|      |                           | objection / "I'd buy if…" / no-pickup reason / delight |  |

Capture especially:
- every objection at checkout distance ("saw price, closed tab" — watch
  `checkout_start` events with no purchase, then ask the venue thread);
- every "I'd buy if …" (different parent, different language, video, price);
- every reason a parent didn't pick up or balked (THE completion spec);
- what the buyer says at session-4 delivery to "what almost stopped you?";
- which FAQ items get opened most (`faq_open` events) — that's the anxiety map.

# DESIGN_SYSTEM.md — heirloom-grade, threading past gift-shop / SaaS-gray / funeral home

North star: **a well-set book that happens to be interactive.** Every screen
should survive this test: *if you printed it, would it look like it belonged
on a bookshelf in the family's house?*

## Voice & tone (the design system's first component)

- Present tense about the storyteller. "Dorothy is telling her story," never
  "preserve her memory" (funeral home) or "unlock her stories!" (gift shop).
- Second person for the family, first person plural for us, sparingly.
- No exclamation points. No "journey." No "memories" as a mass noun where
  "stories" fits. Death is named plainly when it must be named (bereavement
  flow) — euphemism is disrespect.
- Numbers written as words in emotional copy ("four conversations"), digits in
  receipts and schedules.

## Type

- **Display/body: source-serif family** (`Source Serif 4`, fallback Georgia,
  'Times New Roman', serif). Editorial warmth without Garamond-preciousness.
- **UI chrome (buttons, labels, schedule times): system sans**
  (`system-ui, -apple-system, sans-serif`) — small doses only; the page stays
  serif-led.
- Scale (rem): 0.875 / **1.125 (body — 18px minimum everywhere)** / 1.375 /
  1.75 / 2.25 / 3. Line-height 1.65 body, 1.15 display.
- **Storyteller surfaces: body 1.25rem (20px) minimum, 1.75 line-height,
  no text under 1rem, by default — not as an accessibility mode.** A11y modes
  are for products that got the defaults wrong.

## Color

Tokens (light):
```
--paper:   #FAF6F0   (warm off-white, the page)
--ink:     #2B2320   (warm near-black, text)
--soft:    #6B5D55   (secondary text)
--line:    #E6DDD2   (rules, borders)
--accent:  #8A4B2D   (terracotta — actions, links)
--accent-deep: #6E3A21 (hover/active)
--leaf:    #4A5D43   (success, confirmations — sage, not SaaS-green)
--claret:  #7B2D26   (destructive/error — never pure red)
--gold:    #B08D57   (audio elements: waveforms, play states)
```
Dark mode is NOT shipped at launch (DECISION: archive reading happens in
daylight contexts; a bad dark theme is worse than none; revisit post-launch).
Contrast: ink-on-paper 12.4:1; accent-on-paper 7.2:1; all pairs ≥7:1 on
storyteller surfaces, ≥4.5:1 elsewhere — axe-enforced in CI.

## Space, shape, surface

- 8px base grid; content column max 68ch (reading measure), 42ch for
  emotional copy blocks.
- Corners 6px (buttons, inputs) / 10px (cards). Nothing pill-shaped.
- Shadows: one level only (`0 1px 3px rgb(43 35 32 / 0.08)`); depth comes
  from rules and spacing, not elevation theater.
- Photography/imagery: none at launch except family-owned photos inside
  archives. No stock elderly-hands-holding. Decoration budget spent on
  typography and whitespace.

## Signature components

- **Story page:** transcript set like a book page (drop cap optional off),
  audio waveform in --gold under the title; clicking a paragraph plays that
  moment (text↔audio sync is the product's "turn of the page").
- **The vow footer** (every archive page): "This archive belongs to the
  [Family] family. Export everything · Delete everything" — live links, small
  serif, always present. Anti-lock-in as furniture.
- **Consent badge** on every recording: "Recorded with Dorothy's permission,
  March 4" — links to the consent moment's audio. Trust made visible.
- **Schedule card:** the next call rendered like a letterpress invitation,
  not a calendar event. Date in words ("Tuesday morning, the 9th, at ten").
- **Memorial state:** on bereavement, archive chrome shifts: --accent mutes
  to --soft, the storyteller's name gets dates set in small caps, all
  commerce UI disappears from family view. No black banners.

## Interaction rules

- Nothing auto-plays. Audio is sacred; the family presses play.
- Destructive actions: typed confirmation + 7-day undo window (matches the
  deletion promise), described in plain words ("This erases Dorothy's
  recordings for everyone, in 7 days, forever").
- Empty states do emotional work: pre-first-call archive shows the scheduled
  call as "The first conversation happens Tuesday" — never "No data yet."
- Loading states are quiet (subtle rule shimmer), never skeleton-card grids
  (SaaS-gray tell).
- Every form asks in the order trust is built: who you are → the promise
  restated → then the parent's details (fixes L-005).

## Enforcement

Tokens live in `apps/web/src/styles/tokens.css` and are the only color/type
source (eslint bans hex literals in components); axe + Playwright assert the
storyteller-surface type floor and contrast in CI (`./ci.sh a11y`).

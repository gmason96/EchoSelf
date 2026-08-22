# ARTIFACT_WORKFLOW.md — the 24-hour highlight

Completion is the kill risk; the artifact is the hook. Within 24 hours of every
session the family receives something they can *play at dinner*. The next call
gets sold by the parent's own voice, not by our reminder.

## What ships (per session)

1. **A 60–120 second highlight clip** — one story, whole, with a beginning and
   a laugh or a lump in the throat. Not a montage.
2. **The session transcript** (formatted, names corrected).
3. **The delivery email** (template §5 in SCHEDULING_TEMPLATES.md — asks for
   nothing).

## Picking the moment (during the call, not after)

Keep a pen on the prep sheet; when the hair on your arms moves, write the
timestamp. You are listening for, in order of preference:
- a story about the **buyer** ("the day Susan was born…") — guaranteed tears,
  guaranteed forwarding to the whole family;
- a scene with dialogue in it ("so I said to him… and he said…");
- a laugh — theirs, mid-story;
- a sentence that sounds like an epitaph ("we were poor, but I didn't know it").

Choose ONE. The clip should end a beat after the story lands. Resist context;
resist your own voice — trim your question out if the clip works without it.

## Cutting the clip

```bash
# 90 seconds starting at 23:14, gentle fade, no re-encode surprises:
ffmpeg -i s2_2026-09-09.m4a -ss 00:23:14 -t 90 -af "afade=t=out:st=87:d=3" \
       s2_highlight.m4a
```

Listen to it once, all the way, before sending. Ten minutes total if you
timestamped live; never more than thirty.

## The one-page excerpt (alternate/addition)

When the best moment reads better than it sounds (heavy crosstalk, bad line),
send a one-pager instead: parent's name and date up top, then ~300 words of
cleaned transcript of the single story, ending on their best sentence. Plain
text or the printable template — no logos bigger than the words.

## Session 4 finale

The last artifact is the full archive delivery plus one extra: a 3–4 minute
"trailer" cut from all four sessions (same ffmpeg process, concat the moments).
This is the piece families forward to cousins — i.e., our only ad. End it on
the parent's own closing message, never on anything of ours.

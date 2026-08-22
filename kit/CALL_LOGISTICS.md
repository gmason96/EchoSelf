# CALL_LOGISTICS.md — recording, consent, transcripts, storage

## Consent — non-negotiable, every call, ON the recording

Start the recorder, then say, verbatim:

> "Dorothy, before we start I need to ask on the recording: this call is being
> recorded so that [BUYER] and your family can keep it. Is that okay with you?"

Wait for an unambiguous **yes, out loud**. Then:

> "And any time you want something kept off the record, just say so and I'll
> take it out. Anything you say gets removed, no questions."

- A nod described, a "mm", or silence is not consent. No yes → recorder off,
  have a nice unrecorded chat, talk to the buyer after.
- This is asked **every session** — consent is per-call, not per-contract.
  It also satisfies all-party-consent states (CA, FL, IL, PA, WA, MA, etc.);
  we do it in every state regardless.
- Mid-call "don't put that in": mark the timestamp aloud softly ("of course —
  off the record") and cut it before anything is transcribed or delivered.
- **Capacity:** consent must be meaningful. If the parent seems confused about
  who you are or what recording means, stop recording and call the buyer. A
  power of attorney does not substitute for the parent's own comfort.

## Recording setup (pick one, test before session 1)

1. **Preferred — Zoom with phone dial-out** (needs a paid plan + audio
   conferencing option): start a meeting solo, record to *local* disk,
   Invite → Phone → dial the parent. Clean split-channel audio, one button.
2. **iPhone fallback — Rev Call Recorder** (free app): it bridges a
   three-way call and hands you an m4a. Test the merge step twice first.
3. **Last resort — speakerphone + second device** recording in a quiet room.
   Works, sounds like it. Only for a missed-setup emergency, never plan A.

Whichever rig: 10-minute pre-call test, phone on Do Not Disturb, hard line or
full bars, water, prep sheet printed, pen for timestamping highlight moments
as they happen (this makes the 24h artifact a 10-minute job, not an hour).

## File naming & flow

`families/<parent-slug>/s<N>_<YYYY-MM-DD>.m4a` plus `s<N>...transcript.md`,
`s<N>...highlight.m4a`, and a `notes.md` per family (timestamps of highlight
candidates, threads to pick up next session, no-go reminders).

## Transcription — local-first, like we promised

The privacy promise says recordings are never used to train anything and are
heard only by people working on the archive. Cloud transcription vendors make
that promise complicated; local Whisper makes it true by construction:

```bash
pip install openai-whisper   # once; needs ffmpeg
whisper families/dorothy/s1_2026-09-02.m4a --model medium --language en \
        --output_format txt --output_dir families/dorothy/
```

~10 min per hour of audio on a laptop. Proofread names against the intake
(hearing-loss calls mangle proper nouns), format into the transcript template
(header: parent, session, date, interviewer; then speaker-labelled text).

## Storage — local + S3 parity, encrypted

- **Local:** `families/` lives inside an encrypted volume (FileVault/LUKS on
  the operator machine is sufficient at this scale). It is in `.gitignore`;
  family audio never touches git.
- **Parity copy after every session:**
  ```bash
  aws s3 sync families/ s3://continuity-families/ --sse aws:kms
  ```
  Bucket: private, versioned, default KMS encryption, zero public access.
- **Export** (the promise): a family gets their whole folder as a zip of
  ordinary m4a + md files — no proprietary formats, ever.
- **Deletion** (the promise, operationalized): on request, within 7 days:
  `rm -r` local folder, then
  `aws s3 rm s3://continuity-families/<parent-slug>/ --recursive` **plus
  delete all versions** (versioned bucket!), then confirm to the family in
  writing. Log the deletion date in the family's row — keep the log, not
  the data.

## Refund mechanics

Before session 2: full refund, same day, via Stripe dashboard → payment →
refund. After session 2: refund unused sessions in full on request
($37.25/session, round up to $38). Refunds are logged in `sessions.status`
(`refunded`) — SCORECARD.md counts them; we do not quietly forget them.

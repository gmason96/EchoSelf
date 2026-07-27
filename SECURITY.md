# EchoSelf Security & Privacy

Phone numbers, voice samples, transcripts, and goals are treated as sensitive.

## Implemented

**Authentication & sessions**
- scrypt password hashing (stdlib KDF; no custom cryptography)
- HMAC-SHA256 signed session tokens in HttpOnly, SameSite=Lax cookies
  (`Secure` in production); 14-day TTL
- Fixed-window rate limiting on register/login/verification endpoints
- CSRF posture: SameSite cookies + JSON-only mutating endpoints (no HTML-form
  content types accepted by handlers)

**Authorization**
- Every user-owned resource (reminders, calls, transcripts, goals, voice
  profiles, sim calls) is ownership-checked; cross-user access returns 404
  (covered by tests)

**Calls & consent**
- Dispatch refuses to dial without: verified phone + recorded call consent +
  no global opt-out (hard server-side checks, not UI checks)
- Verbal opt-out ("stop calling me") cancels immediately and sets a global
  opt-out flag honored by the scheduler
- ConsentRecord rows (type, version, timestamp, IP, user agent) for terms,
  automated calls, and voice cloning

**Voice cloning restrictions**
- Enrollment requires a verified phone AND an explicit consent action
- Only the authenticated user's voice; no third-party cloning path exists
- No arbitrary speech export endpoint; synthesis happens only inside the
  user's own calls
- Deletion removes samples from disk, requests provider-side voice deletion
  where supported, and falls back to a neutral synthetic voice

**Data protection**
- Voice samples are never public: served only via short-lived (5 min)
  HMAC-signed URLs with path-traversal protection
- Upload limits: allow-listed MIME types, 10 MB size cap, base64 validation
- Users can delete transcripts, voice profile, individual reminders, or the
  entire account (cascading purge + provider voice deletion + anonymization)
- Structured logs mask phone numbers and drop secret-ish keys (password,
  token, code, audio); raw audio and full numbers are never logged

**Provider webhooks**
- Twilio webhooks verified with X-Twilio-Signature (HMAC-SHA1 per Twilio's
  request-validation scheme); rejected requests are logged
- Duplicate/out-of-order webhooks are tolerated idempotently

**Abuse & cost controls**
- Global kill switch (`ECHOSELF_KILL_SWITCH`)
- Per-user daily call cap, per-occurrence call cap (default 3), 5-minute
  minimum gap, 5-minute max call duration, per-turn LLM token cap
- Quiet hours enforced at dispatch and for follow-up scheduling

## Honest limitations (not yet production-grade)

- **Rate limiting is per-process memory.** Behind multiple replicas it must
  move to Redis (compose ships Redis for exactly this).
- **At-rest encryption** relies on the platform (RDS/KMS in the Terraform
  skeleton). SQLite local files and media files are not application-encrypted.
- **`Integration.encrypted_credentials`** is schema-ready but no KMS envelope
  encryption is wired (calendar integration is deferred).
- **No password reset flow** (magic-link/reset email requires an email
  provider; documented future work).
- **No malware scanning of uploads**; size/MIME checks only.
- **Media streams**: real Twilio calls currently use TwiML `<Say>`/`<Gather>`
  (Twilio's TTS/STT), not the ElevenLabs cloned voice over Media Streams. The
  AI disclosure is intact either way.
- **Session revocation list** does not exist (tokens are stateless); deleting
  an account invalidates sessions because the user lookup fails.
- Security review/pen test has not been performed.

Report issues to the maintainers before public disclosure.

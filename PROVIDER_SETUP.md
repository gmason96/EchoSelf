# Provider Setup

Every provider is optional — local mode simulates all of them. Activate real
providers by setting environment variables (see `.env.example`) and restarting.

## Twilio (telephony)

1. Create a Twilio account and buy a voice-capable phone number.
2. Create a **Verify** service (Console → Verify → Services) for SMS phone
   verification; note its `VA…` SID.
3. Set:
   ```
   TELEPHONY_PROVIDER=twilio
   TWILIO_ACCOUNT_SID=AC…
   TWILIO_AUTH_TOKEN=…
   TWILIO_FROM_NUMBER=+1…
   TWILIO_VERIFY_SERVICE_SID=VA…
   PUBLIC_BASE_URL=https://your-domain.example   # must be public HTTPS
   ```
4. Webhooks are configured per-call by the dialer (`Url` + `StatusCallback`
   point at `PUBLIC_BASE_URL/v1/webhooks/telephony/...`), so no console webhook
   configuration is required. Signature verification uses your auth token —
   `PUBLIC_BASE_URL` must exactly match the externally visible URL.
5. Verify with a real handset you own. Trial accounts can only call verified
   numbers — that matches EchoSelf's own policy.

**Current real-call behavior:** answered calls run the same conversation
orchestrator via TwiML `<Gather input="speech">` (Twilio STT + TTS). Media
Streams + ElevenLabs streaming into the call is future work (see CHECKLIST).

## ElevenLabs (voice cloning + TTS)

1. Create an API key with voice-cloning permission (paid tier required for
   instant voice cloning).
2. Set:
   ```
   VOICE_PROVIDER=elevenlabs
   ELEVENLABS_API_KEY=…
   ```
3. Enrollment uploads the user's samples to `POST /v1/voices/add`; synthesis
   uses `POST /v1/text-to-speech/{voice_id}` (`eleven_turbo_v2_5`); profile
   deletion calls `DELETE /v1/voices/{voice_id}`.

## OpenAI (conversation LLM)

1. Set:
   ```
   LLM_PROVIDER=openai
   OPENAI_API_KEY=…
   OPENAI_MODEL=gpt-4o-mini      # any chat model with structured outputs
   ```
2. The runtime call agent uses Chat Completions with a strict JSON schema
   (`say`, `tool_calls`, `should_end_call`) and a 400-token per-turn cap.
   Any provider failure falls back to the deterministic local policy so a
   live call is never stranded.
3. Reminder interpretation currently uses the deterministic parser first (it
   is the schema oracle); LLM-assisted interpretation slots in behind the same
   `LLMProvider.interpret_reminder` interface.

## Deepgram / streaming STT (future)

`SpeechProvider` is the seam (`echoself/providers/base.py`). The MVP
conversation path is text-turn based (browser speech APIs locally; Twilio
`<Gather>` for real calls), so no streaming STT key is required yet.

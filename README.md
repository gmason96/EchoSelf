# EchoSelf

**Your future self, calling at the right moment.**

EchoSelf is an AI accountability assistant that calls you at scheduled times and
speaks in a clearly disclosed synthetic version of your own voice. You create a
reminder in natural language ("Run tomorrow at 3 p.m. — call me five minutes
before"), confirm the interpreted schedule, and EchoSelf phones you, talks with
you, and acts on what you say: complete, snooze, reschedule, skip, cancel, or
opt out — all through server-validated tools.

> Built with a **Python backend** (FastAPI + SQLAlchemy + a database-backed
> durable scheduler) per project preference; the stack mapping from the original
> TypeScript-monorepo spec is documented in [ARCHITECTURE.md](ARCHITECTURE.md).

## Quick start (no credentials needed)

```bash
python3 -m pip install -e ".[dev]"   # or: make install
make demo                            # migrate + seed + launch + demo script
```

Open http://localhost:8000, sign in as `demo@echoself.example` /
`echoself-demo-123`, and follow the printed demo script: jump the demo clock to
the call, answer the simulated call in the browser, say *"Call me again in ten
minutes"*, jump again, answer the follow-up, say *"I'm putting my shoes on
now"*, and watch the reminder complete with a full transcript in Calls.

Local mode simulates telephony, voice cloning, and the language model with
deterministic providers that run through the **same domain services and tool
handlers** as the real integrations — there is no separate fake business logic.

## Commands

| Command | Purpose |
|---|---|
| `make install` | Install dependencies |
| `make dev` | Run API + embedded worker + web app (reload) |
| `make worker` | Standalone worker (production topology) |
| `make test` | Unit + integration + vertical-slice tests |
| `make test-e2e` | Browser end-to-end demo (Playwright + Chromium) |
| `make lint` / `make typecheck` / `make build` | Quality gates |
| `make db-migrate` / `make db-seed` | Schema + demo data |
| `make demo` | One-command demo |
| `docker compose up` | Postgres + Redis + api + worker |

## Real providers

Set the environment variables in [.env.example](.env.example) and switch
`TELEPHONY_PROVIDER=twilio`, `VOICE_PROVIDER=elevenlabs`, `LLM_PROVIDER=openai`.
Step-by-step setup: [PROVIDER_SETUP.md](PROVIDER_SETUP.md).

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — system design, data model, scheduling
- [API.md](API.md) — endpoint reference (OpenAPI live at `/api/docs`)
- [SECURITY.md](SECURITY.md) — security model and honest limitations
- [PROVIDER_SETUP.md](PROVIDER_SETUP.md) — Twilio / ElevenLabs / OpenAI
- [DEPLOYMENT.md](DEPLOYMENT.md) — Docker, AWS/Terraform
- [RUNBOOK.md](RUNBOOK.md) — operations: incidents, kill switch, reconciliation
- [CHECKLIST.md](CHECKLIST.md) — implementation status (done vs. future work)

## Safety commitments

- Calls go **only** to the authenticated user's own verified, consented number.
- Every call **begins with an AI disclosure**; the clone never pretends to be you.
- Voice cloning requires explicit consent; only your own voice; deletable any time
  (provider-side deletion requested where supported).
- "Stop calling me" opts you out immediately, mid-call.
- Quiet hours, per-user daily call caps, per-occurrence call caps, a 5-minute
  minimum gap, 5-minute max call duration, and a global kill switch are enforced
  server-side.

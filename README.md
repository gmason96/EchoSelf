# Continuity

Four guided phone conversations with your mom or dad — recorded, transcribed,
and kept in a private family archive, forever.

## Local development (any machine, no sudo needed)

```bash
git clone git@github.com:gmason96/EchoSelf.git continuity && cd continuity
git checkout claude/startup-selection-diligence-setows
./scripts/dev-setup.sh          # idempotent; re-run any time
./scripts/dev.sh up             # postgres (docker) + api + web
```

Requirements it checks for you: Python 3.11+, Node 20+, pnpm, a Docker
daemon. It provisions everything else user-locally (venv, ffmpeg, chromium,
DB roles + migrations, a `.env.local` with fresh secrets and free ports).

| Command | Does |
|---|---|
| `./scripts/dev-setup.sh --check` | verify the machine, change nothing |
| `./scripts/dev.sh up / down / status / logs` | run the stack |
| `./scripts/dev.sh test` | 86 backend tests vs real Postgres |
| `./scripts/dev.sh e2e` | Playwright golden path + failure paths |
| `./scripts/dev.sh psql` | shell into the database |
| `./scripts/dev.sh reset` | wipe local data and rebuild |
| `./ci.sh all` | the full gauntlet (see DEFINITION_OF_DONE.md) |

Ports are chosen automatically so other projects on the machine are never
disturbed; see `.env.local` for the ones in use.

**Hard stops:** keep Stripe in test mode and Twilio credentials empty
locally. Real keys turn simulated calls into real phone calls.

Start reading at `DEMO.md` (3-minute walkthrough), then `ARCHITECTURE.md`.

# EchoSelf task runner. Python-backend equivalents of the pnpm commands.

PY ?= python3
PORT ?= 8000

.PHONY: install dev test test-e2e lint typecheck build db-migrate db-seed demo worker clean

install:            ## Install runtime + dev dependencies
	$(PY) -m pip install -e ".[dev]"

dev:                ## Run the API + embedded worker + web app (local mode)
	ECHOSELF_ENV=local $(PY) -m uvicorn echoself.main:app --reload --port $(PORT)

worker:             ## Run a standalone worker (production mode uses this)
	$(PY) -m echoself.worker

test:               ## Unit + integration + vertical-slice tests
	$(PY) -m pytest tests/ -q

test-e2e:           ## Browser end-to-end demo (needs Chromium + playwright)
	$(PY) scripts/browser_demo.py

lint:               ## Ruff lint
	$(PY) -m ruff check echoself tests scripts

typecheck:          ## Light static check (compile all modules)
	$(PY) -m compileall -q echoself scripts

build:              ## Production build check: lint + typecheck + tests + docker build context
	$(MAKE) lint typecheck test

db-migrate:         ## Create/upgrade database schema (idempotent)
	$(PY) -c "from echoself.db import create_all; create_all(); print('schema up to date')"

db-seed:            ## Seed the deterministic demo account
	$(PY) scripts/seed.py

demo:               ## One-command demo: migrate, seed, launch, print the script
	$(MAKE) db-migrate db-seed
	@echo ""
	@echo "════════════════════════════════════════════════════════════════"
	@echo " EchoSelf demo — http://localhost:$(PORT)"
	@echo " Sign in:  demo@echoself.example / echoself-demo-123"
	@echo ""
	@echo " 1. The dashboard shows tomorrow's 'Afternoon run' (call 2:55 PM ET)."
	@echo " 2. Click 'Jump to next call' in the demo clock bar."
	@echo " 3. Answer the incoming call. EchoSelf introduces itself."
	@echo " 4. Say: I'm finishing work. Call me again in ten minutes."
	@echo " 5. Click 'Jump to next call' again; answer the follow-up."
	@echo " 6. Say: I'm putting my shoes on now."
	@echo " 7. Open Calls to see both transcripts and tool actions."
	@echo "════════════════════════════════════════════════════════════════"
	@echo ""
	ECHOSELF_ENV=local $(PY) -m uvicorn echoself.main:app --port $(PORT)

clean:
	rm -rf var .pytest_cache .ruff_cache
	find . -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null || true

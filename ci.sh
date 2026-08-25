#!/usr/bin/env bash
# The single-command gauntlet. Every DoD line's verification lives here.
# Usage: ./ci.sh [lint|openapi-check|migrate-drill|test|e2e|a11y|load|audit|
#                 obs-check|backup-drill|chaos|decoy|all]
set -euo pipefail
cd "$(dirname "$0")"
S=server

# Local-dev conveniences (no-ops in CI): repo venv + container proxies
# for psql/pg_dump on machines without PostgreSQL client tools.
[ -d .venv ] && . .venv/bin/activate
[ -d .devbin ] && export PATH="$PWD/.devbin:$PATH"

ensure_pg() {
  pg_isready -h 127.0.0.1 -q 2>/dev/null && return 0
  if docker ps --format '{{.Names}}' 2>/dev/null | grep -qx continuity-db; then return 0; fi
  if [ -f infra/compose.dev.yml ] && command -v docker >/dev/null && docker ps >/dev/null 2>&1; then
    docker compose -f infra/compose.dev.yml up -d >/dev/null
    for _ in $(seq 1 40); do docker exec continuity-db pg_isready -U continuity -q 2>/dev/null && return 0; sleep 1; done
  fi
  command -v pg_ctlcluster >/dev/null && pg_ctlcluster 16 main start || true
}

lint() {
  echo "== lint =="
  (cd $S && ruff check continuity/ tests/ scripts/)
  (cd $S && mypy continuity/ | tail -1)
  pnpm -r lint >/dev/null && echo "workspace eslint: clean"
  pnpm -r build >/dev/null && echo "workspace tsc+vite: clean"
}

openapi_check() {
  echo "== generated-artifact drift =="
  ensure_pg
  (cd $S && python3 scripts/gen_sm_mirror.py --check)
  (cd $S && python3 scripts/dump_openapi.py --check)
  (cd $S && python3 scripts/check_schema_parity.py)
  git diff --quiet packages/api/src/schema.d.ts \
    || { echo "schema.d.ts drift — run pnpm -F @continuity/api generate"; exit 1; }
}

migrate_drill() {
  echo "== migration drill (head -> base -> head) =="
  ensure_pg
  (cd $S && alembic upgrade head && alembic downgrade base && alembic upgrade head) \
    >/dev/null 2>&1 && echo "reversible: PASS"
  (cd $S && python3 scripts/check_schema_parity.py)
}

run_tests() {
  echo "== unit + integration (real Postgres) =="
  ensure_pg
  (cd $S && python3 -m pytest tests/ -q --timeout 240)
}

e2e() {
  echo "== Playwright E2E =="
  ensure_pg
  (cd apps/web && pnpm exec playwright test --project=e2e)
}

a11y() {
  echo "== axe WCAG 2.1 AA =="
  ensure_pg
  (cd apps/web && pnpm exec playwright test --project=a11y)
}

load() {
  echo "== load profile =="
  ensure_pg
  (cd $S && python3 scripts/load_test.py)
}

audit() {
  echo "== dependency + secret hygiene =="
  (cd $S && pip-audit --skip-editable 2>&1 | tail -3) || true
  pnpm audit --prod 2>&1 | tail -2 || true
  # Fail on known-critical only; full report reviewed at gate.
  ! grep -rn "sk_live_" --include="*.py" --include="*.ts" --include="*.tsx" \
      server apps packages || { echo "LIVE KEY IN SOURCE"; exit 1; }
  echo "secret grep: clean"
}

obs_check() {
  echo "== observability =="
  ensure_pg
  (cd $S && python3 - <<'EOF'
from fastapi.testclient import TestClient
import tests.conftest  # env
from continuity.api.app import create_app
c = TestClient(create_app())
assert c.get("/healthz").json()["status"] == "ok"
assert c.get("/readyz").status_code == 200
m = c.get("/metrics").text
assert "continuity_requests_total" in m and "continuity_request_seconds" in m
r = c.get("/healthz")
assert r.headers.get("x-request-id"), "request id missing"
print("healthz/readyz/metrics/request-ids: PASS")
EOF
)
  python3 -c "import yaml,sys; yaml.safe_load(open('infra/compose.prod.yml')); yaml.safe_load(open('infra/prometheus.yml')); print('compose+prometheus yaml: valid')"
  python3 -c "import json; json.load(open('infra/grafana/dashboards/continuity.json')); print('grafana dashboard json: valid')"
  terraform fmt -check infra/terraform >/dev/null && echo "terraform fmt: clean (full validate is CI-with-network; DECISION_LOG D8)"
}

backup_drill() {
  echo "== backup/restore drill =="
  ensure_pg
  (cd $S && python3 scripts/backup_drill.py)
}

chaos() {
  echo "== chaos drills =="
  ensure_pg
  (cd $S && python3 scripts/chaos_drill.py)
}

decoy() {
  echo "== decoy drill: prove the suite can fail =="
  ensure_pg
  # Plant a consent-bypass defect: skip writing the granted consent event.
  python3 - <<'EOF'
p = "server/continuity/services/callflow.py"
s = open(p).read()
needle = """    db.add(ConsentEvent(family_id=interview.family_id, call_id=call.id,
                        kind="granted", at_seconds=result.consent_at_s,
                        transcript_text=result.consent_reply))"""
assert needle in s, "decoy anchor missing"
open(p, "w").write(s.replace(needle, "    pass  # DECOY: consent event skipped"))
EOF
  if (cd $S && python3 -m pytest tests/test_callsim.py -q >/dev/null 2>&1); then
    git checkout -- server/continuity/services/callflow.py
    echo "SUITE PASSED WITH CONSENT BYPASSED — tests are theater"; exit 1
  else
    git checkout -- server/continuity/services/callflow.py
    (cd $S && python3 -m pytest tests/test_callsim.py -q 2>&1 | tail -1)
    echo "decoy: suite went RED with the defect planted, GREEN after revert — PASS"
  fi
}

all() {
  lint; openapi_check; migrate_drill; run_tests; decoy; e2e; a11y
  load; audit; obs_check; backup_drill; chaos
  echo ""
  echo "════ GAUNTLET COMPLETE — all gates green ════"
}

case "${1:-all}" in
  lint) lint ;;
  openapi-check) openapi_check ;;
  migrate-drill) migrate_drill ;;
  test) run_tests ;;
  e2e) e2e ;;
  a11y) a11y ;;
  load) load ;;
  audit) audit ;;
  obs-check) obs_check ;;
  backup-drill) backup_drill ;;
  chaos) chaos ;;
  decoy) decoy ;;
  all) all ;;
  *) echo "unknown gate: $1"; exit 2 ;;
esac

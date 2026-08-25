#!/usr/bin/env bash
# dev.sh — daily driver for local Continuity.
#   up | api | web | down | status | logs | test | e2e | reset | psql | demo
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export PATH="$ROOT/.devbin:$PATH"
COMPOSE="docker compose -f $ROOT/infra/compose.dev.yml"
[ -f "$ROOT/.env.local" ] && set -a && . "$ROOT/.env.local" && set +a
[ -d "$ROOT/.venv" ] && . "$ROOT/.venv/bin/activate"

db_up() {
  docker ps --format '{{.Names}}' | grep -qx continuity-db && return 0
  $COMPOSE up -d >/dev/null
  for _ in $(seq 1 40); do docker exec continuity-db pg_isready -U continuity -q 2>/dev/null && return 0; sleep 1; done
  echo "postgres never became ready" >&2; return 1
}

api() { db_up; exec python -m uvicorn continuity.api.app:app --app-dir "$ROOT/server" \
          --host 127.0.0.1 --port "${API_PORT:-8000}" --reload; }
web() { exec pnpm -C "$ROOT/apps/web" dev; }

case "${1:-up}" in
  up)
    db_up; echo "postgres  ✓ localhost:${CONTINUITY_DB_PORT:-5432}"
    mkdir -p "$ROOT/.localdata"
    # setsid + </dev/null: fully detach so the terminal (or a tool) isn't
    # held open by the children's inherited descriptors.
    ( cd "$ROOT/server" && setsid nohup python -m uvicorn continuity.api.app:app --host 127.0.0.1 \
        --port "${API_PORT:-8000}" --reload >"$ROOT/.localdata/api.log" 2>&1 </dev/null & echo $! > "$ROOT/.localdata/api.pid" )
    ( setsid nohup pnpm -C "$ROOT/apps/web" dev --port "${WEB_PORT:-5173}" \
        >"$ROOT/.localdata/web.log" 2>&1 </dev/null & echo $! > "$ROOT/.localdata/web.pid" )
    for _ in $(seq 1 30); do curl -sf "localhost:${API_PORT:-8000}/healthz" >/dev/null && break; sleep 1; done
    for _ in $(seq 1 30); do curl -sf "localhost:${WEB_PORT:-5173}" >/dev/null && break; sleep 1; done
    echo "api       ✓ http://localhost:${API_PORT:-8000}  (docs: /api/docs · logs: .localdata/api.log)"
    echo "web       ✓ http://localhost:${WEB_PORT:-5173}  (logs: .localdata/web.log)"
    echo
    echo "Stop with: ./scripts/dev.sh down"
    ;;
  api) api ;;
  web) web ;;
  down)
    for p in api web; do
      [ -f "$ROOT/.localdata/$p.pid" ] && { kill "$(cat "$ROOT/.localdata/$p.pid")" 2>/dev/null || true; rm -f "$ROOT/.localdata/$p.pid"; }
    done
    pkill -f "[u]vicorn continuity.api.app" 2>/dev/null || true; pkill -f "[b]in/vite.js" 2>/dev/null || true
    $COMPOSE down >/dev/null 2>&1 || true
    echo "stopped (database volume preserved; 'reset' wipes it)"
    ;;
  status)
    docker ps --filter name=continuity-db --format 'postgres  {{.Status}}' || true
    curl -sf "localhost:${API_PORT:-8000}/healthz" >/dev/null && echo "api       up (:${API_PORT:-8000})" || echo "api       down"
    curl -sf "localhost:${WEB_PORT:-5173}" >/dev/null 2>&1 && echo "web       up (:${WEB_PORT:-5173})" || echo "web       down"
    ;;
  logs) tail -f "$ROOT/.localdata/api.log" "$ROOT/.localdata/web.log" ;;
  test) db_up; cd "$ROOT/server"; exec python -m pytest tests/ "${@:2}" ;;
  e2e)  db_up; cd "$ROOT/apps/web"; exec pnpm exec playwright test "${@:2}" ;;
  psql) db_up; exec docker exec -it continuity-db psql -U continuity -d "${2:-continuity}" ;;
  reset)
    read -rp "Wipe the local database volume? [y/N] " a; [ "$a" = y ] || exit 0
    $COMPOSE down -v >/dev/null 2>&1 || true
    rm -rf "$ROOT/.localdata/objects"; mkdir -p "$ROOT/.localdata/objects"
    "$ROOT/scripts/dev-setup.sh" --skip-node
    ;;
  demo) sed -n '1,80p' "$ROOT/DEMO.md" ;;
  *) sed -n '2,4p' "$0"; exit 2 ;;
esac

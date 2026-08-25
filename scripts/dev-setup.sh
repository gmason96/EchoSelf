#!/usr/bin/env bash
#
# dev-setup.sh — get Continuity running on a fresh machine, idempotently.
#
#   curl -fsSL <raw-url>/scripts/dev-setup.sh | bash -s -- --clone
#   ./scripts/dev-setup.sh                 # inside an existing checkout
#   ./scripts/dev-setup.sh --check         # verify only, change nothing
#
# Design rules:
#   * NO SUDO REQUIRED. Postgres runs in Docker; client tools are container
#     proxies; ffmpeg comes from a PyPI-shipped static build. If passwordless
#     sudo happens to exist, system packages are used instead.
#   * Idempotent. Safe to re-run after a pull, a reboot, or a failed attempt.
#   * Loud. Every step says what it did; the summary states what is missing
#     and exactly how to fix it. It never reports success it did not verify.
#
set -euo pipefail

# ─────────────────────────────────────────────────────────── options ────
CHECK_ONLY=0; USE_DOCKER=1; SKIP_PY=0; SKIP_NODE=0; DO_CLONE=0
REPO_URL="${CONTINUITY_REPO:-git@github.com:gmason96/EchoSelf.git}"
BRANCH="${CONTINUITY_BRANCH:-claude/startup-selection-diligence-setows}"
DB_PORT="${CONTINUITY_DB_PORT:-5432}"
CLONE_DIR="${CONTINUITY_DIR:-$HOME/develop/continuity}"

usage() {
  sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'
  cat <<'USAGE'
Flags:
  --check          Verify the environment and report; make no changes.
  --no-docker      Use a system PostgreSQL on $DB_PORT instead of a container.
  --skip-python    Don't touch the Python venv.
  --skip-node      Don't run pnpm install.
  --clone          Clone the repo first (for a truly bare machine).
  --repo URL       Repo to clone            (default: $CONTINUITY_REPO)
  --branch NAME    Branch to check out      (default: the build branch)
  --dir PATH       Where to clone           (default: ~/develop/continuity)
  --db-port N      Host port for Postgres   (default: 5432)
  -h, --help       This text.
USAGE
}

while [ $# -gt 0 ]; do
  case "$1" in
    --check) CHECK_ONLY=1 ;;
    --no-docker) USE_DOCKER=0 ;;
    --skip-python) SKIP_PY=1 ;;
    --skip-node) SKIP_NODE=1 ;;
    --clone) DO_CLONE=1 ;;
    --repo) REPO_URL="$2"; shift ;;
    --branch) BRANCH="$2"; shift ;;
    --dir) CLONE_DIR="$2"; shift ;;
    --db-port) DB_PORT="$2"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown flag: $1" >&2; usage; exit 2 ;;
  esac
  shift
done

# ─────────────────────────────────────────────────────────── output ─────
if [ -t 1 ]; then
  B=$'\033[1m'; DIM=$'\033[2m'; GRN=$'\033[32m'; YEL=$'\033[33m'; RED=$'\033[31m'; RST=$'\033[0m'
else B=""; DIM=""; GRN=""; YEL=""; RED=""; RST=""; fi
step() { printf "\n%s==> %s%s\n" "$B" "$*" "$RST"; }
ok()   { printf "  %s✓%s %s\n" "$GRN" "$RST" "$*"; }
warn() { printf "  %s!%s %s\n" "$YEL" "$RST" "$*"; WARNINGS+=("$*"); }
bad()  { printf "  %s✗%s %s\n" "$RED" "$RST" "$*"; FAILURES+=("$*"); }
info() { printf "  %s%s%s\n" "$DIM" "$*" "$RST"; }
WARNINGS=(); FAILURES=()

# ─────────────────────────────────────────────────── platform probe ─────
step "Probing this machine"
OS="$(uname -s)"; ARCH="$(uname -m)"
DISTRO="unknown"
if [ "$OS" = "Darwin" ]; then DISTRO="macos"
elif [ -f /etc/os-release ]; then . /etc/os-release; DISTRO="${ID:-linux}"; fi
grep -qi microsoft /proc/version 2>/dev/null && WSL=1 || WSL=0
info "$OS/$ARCH · $DISTRO$([ "$WSL" = 1 ] && echo ' (WSL)')"

SUDO=""
if [ "$(id -u)" = 0 ]; then SUDO="";
elif sudo -n true 2>/dev/null; then SUDO="sudo"; fi
PKG=""
if [ -n "$SUDO" ] || [ "$(id -u)" = 0 ]; then
  for c in apt-get dnf pacman apk; do command -v $c >/dev/null && { PKG="$c"; break; }; done
fi
command -v brew >/dev/null && [ "$DISTRO" = macos ] && PKG="brew"
if [ -n "$PKG" ]; then info "package manager: $PKG (privileged install available)"
else info "no privileged installs — user-local strategies only"; fi

pkg_install() {  # pkg_install <apt-name> [brew-name]
  local apt_name="$1" brew_name="${2:-$1}"
  case "$PKG" in
    apt-get) $SUDO apt-get update -qq && $SUDO DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "$apt_name" ;;
    dnf)     $SUDO dnf install -y -q "$apt_name" ;;
    pacman)  $SUDO pacman -Sy --noconfirm "$apt_name" ;;
    apk)     $SUDO apk add --quiet "$apt_name" ;;
    brew)    brew install "$brew_name" ;;
    *) return 1 ;;
  esac
}

ver_ge() { [ "$(printf '%s\n%s' "$2" "$1" | sort -V | head -1)" = "$2" ]; }

port_free() {  # a dev machine usually has other projects running; never steal
  local p="$1"
  if command -v ss >/dev/null;   then ! ss -ltn  2>/dev/null | grep -q ":$p "; return $?; fi
  if command -v nc >/dev/null;   then ! nc -z 127.0.0.1 "$p" 2>/dev/null;      return $?; fi
  ! (exec 3<>"/dev/tcp/127.0.0.1/$p") 2>/dev/null
}
pick_port() {  # pick_port <preferred> <label> -> echoes a free port
  local want="$1" label="$2" p="$1"
  for _ in $(seq 0 40); do
    port_free "$p" && { [ "$p" != "$want" ] && info "$label: $want busy -> using $p" >&2; echo "$p"; return; }
    p=$((p+1))
  done
  echo "$want"
}

# ────────────────────────────────────────────────────── repo location ───
step "Locating the repository"
if [ $DO_CLONE = 1 ]; then
  if [ -d "$CLONE_DIR/.git" ]; then
    info "already cloned at $CLONE_DIR"; ROOT="$CLONE_DIR"
  else
    [ $CHECK_ONLY = 1 ] && { info "would clone $REPO_URL -> $CLONE_DIR"; ROOT="$CLONE_DIR"; } || {
      mkdir -p "$(dirname "$CLONE_DIR")"
      git clone --branch "$BRANCH" "$REPO_URL" "$CLONE_DIR"
      ROOT="$CLONE_DIR"; ok "cloned $BRANCH"
    }
  fi
else
  SELF="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  ROOT="$(cd "$SELF/.." && pwd)"
  [ -f "$ROOT/server/pyproject.toml" ] || { bad "not inside the repo (looked at $ROOT). Use --clone."; exit 1; }
fi
cd "$ROOT"; ok "repo: $ROOT"
info "branch: $(git branch --show-current 2>/dev/null || echo 'n/a')"

# ─────────────────────────────────────────────────────── core tools ─────
step "Core tools"

# --- python -------------------------------------------------------------
PY=""
for c in python3.12 python3.11 python3; do
  command -v $c >/dev/null || continue
  v="$($c -c 'import sys;print("%d.%d"%sys.version_info[:2])')"
  ver_ge "$v" "3.11" && { PY="$c"; break; }
done
if [ -n "$PY" ]; then ok "python $($PY -V 2>&1 | awk '{print $2}') ($PY)"
else
  bad "python >= 3.11 not found"
  [ -n "$PKG" ] && info "try: $PKG install python3" || info "install python 3.11+ (pyenv works without root)"
fi

# --- node / pnpm --------------------------------------------------------
if command -v node >/dev/null && ver_ge "$(node -v | tr -d v)" "20.0.0"; then
  ok "node $(node -v)"
else
  bad "node >= 20 not found"
  info "no-root option: curl -fsSL https://fnm.vercel.app/install | bash && fnm install 20"
fi
if command -v pnpm >/dev/null; then ok "pnpm $(pnpm --version)"
elif command -v corepack >/dev/null; then
  [ $CHECK_ONLY = 1 ] && warn "pnpm missing (corepack can enable it)" || {
    corepack enable pnpm >/dev/null 2>&1 && ok "pnpm enabled via corepack" || warn "corepack enable failed; run: npm i -g pnpm"; }
else warn "pnpm missing — run: npm i -g pnpm"; fi

# --- ffmpeg (audio pipeline: clips, redaction cuts, sim audio) ----------
mkdir -p "$ROOT/.devbin"
if command -v ffmpeg >/dev/null; then ok "ffmpeg $(ffmpeg -version | head -1 | awk '{print $3}') (system)"
elif [ -x "$ROOT/.devbin/ffmpeg" ]; then ok "ffmpeg (repo-local .devbin)"
elif [ $CHECK_ONLY = 1 ]; then warn "ffmpeg missing (setup would install a user-local static build)"
else
  if [ -n "$PKG" ] && pkg_install ffmpeg 2>/dev/null; then ok "ffmpeg installed via $PKG"
  else
    info "no sudo — fetching a static ffmpeg from PyPI (imageio-ffmpeg)"
    FF=""
    if [ -n "$PY" ]; then
      "$PY" -m pip install --quiet --user imageio-ffmpeg 2>/dev/null || true
      FF="$("$PY" - <<'PYEOF' 2>/dev/null || true
try:
    import imageio_ffmpeg, sys
    sys.stdout.write(imageio_ffmpeg.get_ffmpeg_exe())
except Exception:
    pass
PYEOF
)"
    fi
    if [ -n "$FF" ] && [ -x "$FF" ]; then
      ln -sf "$FF" "$ROOT/.devbin/ffmpeg"; ok "ffmpeg linked into .devbin ($FF)"
    else
      warn "could not provision ffmpeg — audio artifacts/redaction will fail"
      info "fix: install ffmpeg yourself, or pip install imageio-ffmpeg"
    fi
  fi
fi

# --- docker / database engine ------------------------------------------
DB_MODE="none"
if [ $USE_DOCKER = 1 ] && command -v docker >/dev/null && docker ps >/dev/null 2>&1; then
  DB_MODE="docker"; ok "docker $(docker --version | awk '{print $3}' | tr -d ,) (daemon responding)"
  docker compose version >/dev/null 2>&1 || { bad "docker compose v2 plugin missing"; DB_MODE="none"; }
elif command -v pg_isready >/dev/null && pg_isready -h 127.0.0.1 -p "$DB_PORT" >/dev/null 2>&1; then
  DB_MODE="system"; ok "system PostgreSQL responding on $DB_PORT"
else
  if [ $USE_DOCKER = 1 ]; then
    bad "no Docker daemon and no PostgreSQL on $DB_PORT"
    info "start Docker Desktop / dockerd, or pass --no-docker with a local server"
  else bad "no PostgreSQL on port $DB_PORT (--no-docker was given)"; fi
fi

[ ${#FAILURES[@]} -gt 0 ] && [ $CHECK_ONLY = 0 ] && {
  printf "\n%sBlocked by missing prerequisites above.%s\n" "$RED" "$RST"; exit 1; }

# ───────────────────────────────────────────────────── python deps ──────
VENV="$ROOT/.venv"
if [ $SKIP_PY = 0 ] && [ -n "$PY" ]; then
  step "Python environment"
  if [ $CHECK_ONLY = 1 ]; then
    [ -d "$VENV" ] && ok "venv present ($VENV)" || warn "venv missing (setup would create it)"
  else
    [ -d "$VENV" ] || "$PY" -m venv "$VENV"
    # shellcheck disable=SC1091
    . "$VENV/bin/activate"
    python -m pip install --quiet --upgrade pip
    python -m pip install --quiet -e "$ROOT/server[dev]"
    ok "venv ready: $(python -V 2>&1 | awk '{print $2}'), server deps installed"
    python -c "import fastapi, sqlalchemy, alembic, structlog, argon2, cryptography, stripe" \
      && ok "imports verified" || bad "dependency import failed"
  fi
fi

# ─────────────────────────────────────────────────────── node deps ──────
if [ $SKIP_NODE = 0 ] && command -v pnpm >/dev/null; then
  step "Workspace dependencies"
  if [ $CHECK_ONLY = 1 ]; then
    [ -d "$ROOT/node_modules" ] && ok "node_modules present" || warn "node_modules missing"
  else
    (cd "$ROOT" && pnpm install --silent) && ok "pnpm workspace installed"
    # Browser for the E2E suite. Pre-provisioned images are honoured by
    # playwright.config.ts; otherwise fetch Playwright's own chromium.
    if [ -n "${PLAYWRIGHT_CHROMIUM:-}" ] && [ -x "${PLAYWRIGHT_CHROMIUM}" ]; then
      ok "chromium: using PLAYWRIGHT_CHROMIUM"
    elif [ -x /opt/pw-browsers/chromium ]; then ok "chromium: pre-provisioned image"
    elif (cd "$ROOT/apps/web" && pnpm exec playwright install chromium >/dev/null 2>&1); then
      ok "chromium installed for Playwright"
    else
      warn "chromium not installed — ./ci.sh e2e and a11y will fail"
      info "fix: pnpm -C apps/web exec playwright install --with-deps chromium"
    fi
  fi
fi

# ───────────────────────────────────────────────────────── database ─────
step "Ports"
# If our own container already exists, inherit ITS port — re-running setup
# must not walk the port forward every time.
EXISTING_DB_PORT="$(docker inspect -f '{{range $p, $c := .NetworkSettings.Ports}}{{if $c}}{{(index $c 0).HostPort}}{{end}}{{end}}' continuity-db 2>/dev/null || true)"
if [ -n "$EXISTING_DB_PORT" ]; then
  DB_PORT="$EXISTING_DB_PORT"; info "reusing existing continuity-db port $DB_PORT"
else
  DB_PORT="$(pick_port "$DB_PORT" 'postgres')"
fi
API_PORT="$(pick_port "${CONTINUITY_API_PORT:-8000}" 'api')"
WEB_PORT="$(pick_port "${CONTINUITY_WEB_PORT:-5173}" 'web')"
ok "postgres $DB_PORT · api $API_PORT · web $WEB_PORT"

step "Database"
export PATH="$ROOT/.devbin:$PATH"   # container proxies for psql & friends
PSQL_ADMIN="postgresql://continuity:continuity@127.0.0.1:$DB_PORT/postgres"

if [ $CHECK_ONLY = 1 ]; then
  case "$DB_MODE" in
    docker) docker inspect continuity-db >/dev/null 2>&1 && ok "db container exists" || warn "db container not created yet" ;;
    system) ok "system postgres in use" ;;
  esac
else
  if [ "$DB_MODE" = docker ]; then
    CONTINUITY_DB_PORT="$DB_PORT" docker compose -f "$ROOT/infra/compose.dev.yml" up -d >/dev/null
    printf "  waiting for postgres"
    for i in $(seq 1 40); do
      if docker exec continuity-db pg_isready -U continuity -q 2>/dev/null; then break; fi
      printf "."; sleep 1
      [ "$i" = 40 ] && { printf "\n"; bad "postgres did not become ready"; exit 1; }
    done
    printf "\n"; ok "postgres container healthy on $DB_PORT"
  fi

  # Roles are cluster-level (DECISION_LOG D9): bootstrap, never migrate.
  if [ "$DB_MODE" = docker ]; then
    docker exec -i continuity-db psql -U continuity -d postgres -q < "$ROOT/infra/db_bootstrap.sql"
  else
    psql "$PSQL_ADMIN" -q -f "$ROOT/infra/db_bootstrap.sql"
  fi
  ok "roles bootstrapped (continuity, continuity_app)"

  for db in continuity continuity_test; do
    if [ "$DB_MODE" = docker ]; then
      exists=$(docker exec -i continuity-db psql -U continuity -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='$db'")
      [ "$exists" = 1 ] || docker exec -i continuity-db psql -U continuity -d postgres -q -c "CREATE DATABASE $db OWNER continuity"
    else
      exists=$(psql "$PSQL_ADMIN" -tAc "SELECT 1 FROM pg_database WHERE datname='$db'")
      [ "$exists" = 1 ] || psql "$PSQL_ADMIN" -q -c "CREATE DATABASE $db OWNER continuity"
    fi
  done
  ok "databases present: continuity, continuity_test"

  if [ -d "$VENV" ]; then
    # shellcheck disable=SC1091
    . "$VENV/bin/activate"
    for db in continuity continuity_test; do
      (cd "$ROOT/server" && CONTINUITY_ADMIN_DATABASE_URL="postgresql+psycopg://continuity:continuity@127.0.0.1:$DB_PORT/$db" \
        alembic upgrade head >/dev/null) && ok "migrations applied: $db"
    done
  fi
fi

# ───────────────────────────────────────────────────────────── env ──────
step "Environment file"
ENVF="$ROOT/.env.local"
if [ -f "$ENVF" ]; then
  # Preserve hand edits, but ports are machine facts: re-sync them or the
  # app silently points at another project's database.
  if [ $CHECK_ONLY = 0 ]; then
    sed -i.bak -E \
      -e "s|(127\\.0\\.0\\.1:)[0-9]+(/continuity)|\\1$DB_PORT\\2|g" \
      -e "s|^CONTINUITY_DB_PORT=.*|CONTINUITY_DB_PORT=$DB_PORT|" \
      -e "s|^API_PORT=.*|API_PORT=$API_PORT|" \
      -e "s|^WEB_PORT=.*|WEB_PORT=$WEB_PORT|" \
      -e "s|^CONTINUITY_WEB_URL=.*|CONTINUITY_WEB_URL=http://localhost:$WEB_PORT|" \
      -e "s|^CONTINUITY_BASE_URL=.*|CONTINUITY_BASE_URL=http://localhost:$API_PORT|" "$ENVF"
    rm -f "$ENVF.bak"
    grep -q '^CONTINUITY_DB_PORT=' "$ENVF" || printf 'CONTINUITY_DB_PORT=%s\nAPI_PORT=%s\nWEB_PORT=%s\n' "$DB_PORT" "$API_PORT" "$WEB_PORT" >> "$ENVF"
  fi
  ok ".env.local kept (ports synced to $DB_PORT/$API_PORT/$WEB_PORT)"
elif [ $CHECK_ONLY = 1 ]; then warn ".env.local missing (setup would generate it)"
else
  SECRET="$( (command -v openssl >/dev/null && openssl rand -hex 32) || \
             (head -c32 /dev/urandom | od -An -tx1 | tr -d ' \n') )"
  cat > "$ENVF" <<ENVEOF
# Local development. Generated by scripts/dev-setup.sh — safe to edit.
# HARD STOPS: keep Stripe in TEST mode and Twilio credentials EMPTY. Real
# keys turn simulated calls into real phone calls to real elderly people.
CONTINUITY_ENV=dev
CONTINUITY_SECRET_KEY=$SECRET
CONTINUITY_DATABASE_URL=postgresql+psycopg://continuity_app:app@127.0.0.1:$DB_PORT/continuity
CONTINUITY_ADMIN_DATABASE_URL=postgresql+psycopg://continuity:continuity@127.0.0.1:$DB_PORT/continuity
CONTINUITY_OBJECT_STORE_DIR=$ROOT/.localdata/objects
CONTINUITY_WEB_URL=http://localhost:$WEB_PORT
CONTINUITY_BASE_URL=http://localhost:$API_PORT
CONTINUITY_DB_PORT=$DB_PORT
API_PORT=$API_PORT
WEB_PORT=$WEB_PORT
CONTINUITY_PROVIDERS=fake
CONTINUITY_REMINDERS_ENABLED=false
CONTINUITY_STRIPE_SECRET_KEY=
CONTINUITY_STRIPE_WEBHOOK_SECRET=
CONTINUITY_TWILIO_ACCOUNT_SID=
CONTINUITY_TWILIO_AUTH_TOKEN=
ENVEOF
  mkdir -p "$ROOT/.localdata/objects"
  ok "generated .env.local with a fresh secret key"
fi

# ──────────────────────────────────────────────── generated artifacts ───
if [ $CHECK_ONLY = 0 ] && [ -d "$VENV" ]; then
  step "Generated artifacts"
  # shellcheck disable=SC1091
  . "$VENV/bin/activate"
  (cd "$ROOT/server" && python scripts/gen_sm_mirror.py >/dev/null && ok "state-machine mirror in sync")
  (cd "$ROOT/server" && CONTINUITY_ENV=test python scripts/dump_openapi.py >/dev/null && ok "openapi schema dumped")
  if command -v pnpm >/dev/null; then
    (cd "$ROOT" && pnpm -F @continuity/api generate >/dev/null 2>&1) && ok "typed API client generated" \
      || warn "client generation skipped (pnpm -F @continuity/api generate)"
  fi
fi

# ──────────────────────────────────────────────────────── verify ────────
step "Verification"
if [ $CHECK_ONLY = 0 ] && [ -d "$VENV" ]; then
  # shellcheck disable=SC1091
  . "$VENV/bin/activate"
  (cd "$ROOT/server" \
     && CONTINUITY_ENV=test \
        CONTINUITY_DATABASE_URL="postgresql+psycopg://continuity_app:app@127.0.0.1:$DB_PORT/continuity_test" \
        CONTINUITY_ADMIN_DATABASE_URL="postgresql+psycopg://continuity:continuity@127.0.0.1:$DB_PORT/continuity_test" \
        python - <<'PYEOF'
import os
from fastapi.testclient import TestClient
from continuity.api.app import create_app
c = TestClient(create_app())
assert c.get("/healthz").json()["status"] == "ok", "healthz failed"
r = c.get("/readyz")
assert r.status_code == 200, f"readyz {r.status_code}: {r.json()} (database wiring is wrong)"
print("  healthz ok · readyz ok (database reachable)")
PYEOF
) && ok "API boots and answers health checks" || bad "API failed to boot"
fi

# ──────────────────────────────────────────────────────── summary ───────
printf "\n%s──────── summary ────────%s\n" "$B" "$RST"
if [ ${#FAILURES[@]} -gt 0 ]; then
  printf "%sBlocking:%s\n" "$RED" "$RST"; for f in "${FAILURES[@]}"; do echo "  ✗ $f"; done
fi
if [ ${#WARNINGS[@]} -gt 0 ]; then
  printf "%sWarnings:%s\n" "$YEL" "$RST"; for w in "${WARNINGS[@]}"; do echo "  ! $w"; done
fi
if [ ${#FAILURES[@]} -eq 0 ]; then
  printf "%sReady.%s\n\n" "$GRN" "$RST"
  cat <<'NEXT'
  Start everything:      ./scripts/dev.sh up        (db + api + web)
  Run the test suite:    ./scripts/dev.sh test
  Full gauntlet:         ./ci.sh all
  Guided demo:           see DEMO.md
  Stop the database:     ./scripts/dev.sh down
NEXT
fi
[ ${#FAILURES[@]} -eq 0 ]

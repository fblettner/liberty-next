#!/usr/bin/env bash
#
# Liberty Next — run / dev helper.
#
#   ./start.sh            build the frontend if stale, then run FastAPI serving the
#                         React SPA *and* the API on one port (default :8000). This is
#                         the "only FastAPI, routing to the React frontend" mode.
#   ./start.sh dev        same, but with auto-reload (best while iterating on the backend).
#   ./start.sh api        FastAPI only — skip the frontend build (API-only, or serve
#                         whatever's already in frontend/dist).  `./start.sh api dev` adds reload.
#   ./start.sh build      build the frontend into frontend/dist (no server).
#   ./start.sh frontend   run the Vite dev server (:5173, hot reload). It proxies the API
#                         paths to :8000 — run `./start.sh api dev` in another terminal.
#   ./start.sh init-db    bootstrap the auth store + an `admin` user (creates config/auth.toml with
#                         the default `[auth] backend = "toml"`; with `backend = "db"` it creates the
#                         ly2_* tables on the configured pool instead — needs that DB reachable).
#   ./start.sh init-config  copy config/{connectors,dictionary,menus,screens,charts,dashboards}.toml.example → the real files
#                         if they don't exist (these aren't committed — per-deployment / licensed-app
#                         config; run `liberty-migrate` to fill them from a v1 DB). `serve`/`dev` do
#                         this automatically too.
#
# The built React app lives in frontend/dist and is served by FastAPI (liberty/main.py),
# which mounts it at "/" after the API routes — no copying to a "public" folder needed.
# To serve the static files from elsewhere, set [app] static_dir in config/app.toml.
#
# Env overrides:
#   HOST, PORT, VENV         e.g. PORT=9000 ./start.sh — unset, HOST and PORT are app.toml's [app] host / port (what
#                            Liberty → App settings shows: 0.0.0.0 = every address of the machine, so another
#                            machine — a Tailscale peer — reaches it; 127.0.0.1 = this machine only)
#   LIBERTY_APPS_DIR         path to the liberty-apps repo's `config/` dir; when set,
#                            every per-section TOML (connectors / dictionary / menus /
#                            screens / charts / dashboards) is loaded from there instead
#                            of the local `config/`. See ../liberty-apps/README.md.
#                            `auth.toml` stays per-installation under the local `config/`.
#   LIBERTY_JWT_SECRET       JWT signing key — unset = ephemeral key (tokens die on restart)
#   LIBERTY_MASTER_KEY       v1 ENC: field-decryption key (must equal v1's MASTER_KEY)
#   LIBERTY_LICENSE_KEY      RS256 JWT unlocking `licensed = true` connectors
#   ANTHROPIC_API_KEY        for the AI assistant
#   LIBERTY_APP_CONFIG       the app.toml to load — unset = config/app-dev.toml when it exists (a
#                            developer's own, gitignored: encrypted keys, [connectors] pools_path),
#                            else config/app.toml
set -euo pipefail
cd "$(dirname "$0")"

VENV="${VENV:-.venv}"
PY="$VENV/bin/python"
if [ -z "${LIBERTY_APP_CONFIG:-}" ] && [ -f config/app-dev.toml ]; then
  export LIBERTY_APP_CONFIG=config/app-dev.toml
fi

die() { echo "error: $*" >&2; exit 1; }

[ -x "$PY" ] || die "no virtualenv at '$VENV/' — create it:
  python3.12 -m venv $VENV && $VENV/bin/pip install -e '.[dev]'"

# the address and port: HOST / PORT when given, else app.toml's [app] host / port as Liberty reads them
if [ -z "${HOST:-}" ] || [ -z "${PORT:-}" ]; then
  read -r CFG_HOST CFG_PORT < <("$PY" -c 'from liberty.config import load_settings; a = load_settings().app; print(a.host, a.port)' 2>/dev/null || echo "127.0.0.1 8000")
  HOST="${HOST:-$CFG_HOST}"
  PORT="${PORT:-$CFG_PORT}"
fi

build_frontend() {
  [ -d frontend ] || { echo "(no frontend/ directory — running API-only)"; return 0; }
  command -v npm >/dev/null 2>&1 || die "npm not found — install Node.js (>= 20) to build the frontend"
  (
    cd frontend
    [ -d node_modules ] || { echo "==> installing frontend deps (npm install)…"; npm install; }
    echo "==> building frontend → frontend/dist …"
    npm run build
  )
}

frontend_stale() {
  # Rebuild when dist/ is missing or any source / config file is newer than the build.
  [ -f frontend/dist/index.html ] || return 0
  [ -n "$(find frontend/src frontend/index.html frontend/package.json frontend/vite.config.ts frontend/tsconfig.json \
            -newer frontend/dist/index.html 2>/dev/null)" ]
}

maybe_build_frontend() {
  [ -d frontend ] || return 0
  if frontend_stale; then build_frontend; else echo "==> frontend/dist is up to date"; fi
}

init_config() {  # copy the *.example templates to the real (uncommitted) config files when absent
  # When LIBERTY_APPS_DIR is set, per-section TOML lives in the liberty-apps repo
  # (see ../liberty-apps/README.md) — don't seed local copies in config/ then.
  if [ -n "${LIBERTY_APPS_DIR:-}" ]; then
    return 0
  fi
  local f changed=0
  for f in connectors dictionary menus screens charts dashboards; do
    if [ ! -f "config/$f.toml" ] && [ -f "config/$f.toml.example" ]; then
      cp "config/$f.toml.example" "config/$f.toml"
      echo "==> created config/$f.toml from the template (edit it, or run liberty-migrate to fill it)"
      changed=1
    fi
  done
  [ "$changed" = 1 ] || true
}

run_api() {  # $1 = "dev" → enable --reload
  local extra=()
  [ "${1:-}" = "dev" ] && extra=(--reload)
  init_config
  [ -f config/auth.toml ] || echo "==> config/auth.toml missing — no users yet. Run: ./start.sh init-db   (bootstraps an 'admin')"
  [ -n "${LIBERTY_JWT_SECRET:-}" ] || echo "==> LIBERTY_JWT_SECRET unset → ephemeral JWT key (tokens won't survive a restart)"
  # ``LIBERTY_APPS_DIR`` (when set) redirects every per-section default config_path to
  # ``${LIBERTY_APPS_DIR}/<file>.toml`` — that's the liberty-apps private repo. Print it
  # so an operator can verify the deployment is pointed at the right place.
  if [ -n "${LIBERTY_APPS_DIR:-}" ]; then
    echo "==> LIBERTY_APPS_DIR=$LIBERTY_APPS_DIR   (per-section TOML loaded from there)"
    [ -d "$LIBERTY_APPS_DIR" ] || echo "==> warning: \$LIBERTY_APPS_DIR does not exist or isn't a directory"
  fi
  echo "==> FastAPI on http://$HOST:$PORT   (SPA: /   API: /api/…   docs: /docs   sio: /socket.io/)"
  # ``asgi_app`` = the Socket.IO + FastAPI wrapped ASGI app (so /socket.io/*
  # reaches the SIO engine; everything else falls through to FastAPI).
  exec "$PY" -m uvicorn liberty.main:asgi_app --host "$HOST" --port "$PORT" ${extra[@]+"${extra[@]}"}
}

cmd="${1:-serve}"
case "$cmd" in
  serve)              maybe_build_frontend; run_api ;;
  dev)                maybe_build_frontend; run_api dev ;;
  api)                run_api "${2:-}" ;;
  build)              build_frontend ;;
  frontend)
    [ -d frontend ] || die "no frontend/ directory"
    command -v npm >/dev/null 2>&1 || die "npm not found"
    cd frontend
    [ -d node_modules ] || npm install
    exec npm run dev
    ;;
  init-db)            shift; exec "$VENV/bin/liberty-admin" init-db "$@" ;;
  init-config)        init_config; echo "done." ;;
  -h|--help|help)
    grep -E '^#( |$)' "$0" | sed 's/^# \{0,1\}//'
    ;;
  *)
    die "unknown command '$cmd' — try: serve | dev | api | build | frontend | init-db | init-config | help"
    ;;
esac

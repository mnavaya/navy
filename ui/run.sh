#!/usr/bin/env bash
# Start Morut Ops Console (FastAPI)
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$DIR/.." && pwd)"
cd "$DIR"

if [[ ! -d .venv ]]; then
  python3 -m venv .venv
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install -r requirements.txt
fi

export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
# Prefer MORUT_*; keep RGH_* as aliases
export MORUT_ENV="${MORUT_ENV:-${RGH_ENV:-dev}}"
export RGH_ENV="${RGH_ENV:-$MORUT_ENV}"

if [[ "${MORUT_ENV}" == "prod" && -z "${MORUT_UI_SECRET:-${RGH_UI_SECRET:-}}" ]]; then
  echo "ERROR: MORUT_UI_SECRET (or RGH_UI_SECRET) must be set when MORUT_ENV=prod (fail closed)" >&2
  exit 1
fi
_GEN="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
export MORUT_UI_SECRET="${MORUT_UI_SECRET:-${RGH_UI_SECRET:-$_GEN}}"
export RGH_UI_SECRET="${RGH_UI_SECRET:-$MORUT_UI_SECRET}"

# Cookie Secure flag: default true in prod, false in dev
if [[ -z "${MORUT_COOKIE_SECURE:-${RGH_COOKIE_SECURE:-}}" ]]; then
  if [[ "${MORUT_ENV}" == "prod" ]]; then
    export MORUT_COOKIE_SECURE=1
  else
    export MORUT_COOKIE_SECURE=0
  fi
else
  export MORUT_COOKIE_SECURE="${MORUT_COOKIE_SECURE:-$RGH_COOKIE_SECURE}"
fi
export RGH_COOKIE_SECURE="${RGH_COOKIE_SECURE:-$MORUT_COOKIE_SECURE}"

# Badge login default on in dev
export MORUT_ALLOW_BADGE_LOGIN="${MORUT_ALLOW_BADGE_LOGIN:-${RGH_ALLOW_BADGE_LOGIN:-1}}"

PORT="${PORT:-8501}"
HOST="${HOST:-127.0.0.1}"

echo "Morut Ops Console → http://127.0.0.1:${PORT} (bind ${HOST})"
echo "MORUT_ENV=${MORUT_ENV} MORUT_COOKIE_SECURE=${MORUT_COOKIE_SECURE} MORUT_REQUIRE_MFA=${MORUT_REQUIRE_MFA:-${RGH_REQUIRE_MFA:-0}} BADGE_LOGIN=${MORUT_ALLOW_BADGE_LOGIN}"
echo "Synthetic data banner enabled; decision support only."
exec .venv/bin/uvicorn app.main:app --host "$HOST" --port "$PORT" --proxy-headers

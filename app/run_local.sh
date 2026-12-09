#!/usr/bin/env bash
# Start the Zygos demo locally: app/run_local.sh [PORT]
# Bundle: $ZYGOS_BUNDLE_DIR, else app/bundle (real ML bundle), else app/.dev-bundle (built if missing).
# Needs uv (https://docs.astral.sh/uv/); creates app/.venv on first run.
set -euo pipefail
APP="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT="${1:-${PORT:-8000}}"

if [ ! -x "$APP/.venv/bin/python" ]; then
  uv venv -q -p 3.12 "$APP/.venv"
fi
uv pip install -q -p "$APP/.venv/bin/python" -r "$APP/requirements-dev.txt"

if [ -z "${ZYGOS_BUNDLE_DIR:-}" ]; then
  if [ -f "$APP/bundle/meta.json" ]; then
    ZYGOS_BUNDLE_DIR="$APP/bundle"
  else
    [ -f "$APP/.dev-bundle/meta.json" ] || "$APP/.venv/bin/python" "$APP/dev/make_dev_bundle.py" "$APP/.dev-bundle"
    ZYGOS_BUNDLE_DIR="$APP/.dev-bundle"
  fi
fi
export ZYGOS_BUNDLE_DIR
# The pair score is the shared research module src/zygos/pair/score.py.
export PYTHONPATH="$APP/../src${PYTHONPATH:+:$PYTHONPATH}"
echo "zygos: bundle $ZYGOS_BUNDLE_DIR, http://127.0.0.1:$PORT"
exec "$APP/.venv/bin/python" -m uvicorn server.main:app --app-dir "$APP" --host 127.0.0.1 --port "$PORT"

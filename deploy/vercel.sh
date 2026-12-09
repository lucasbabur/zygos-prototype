#!/usr/bin/env bash
# Build deploy/vercel/ from app/ + src/zygos/pair and deploy it to Vercel production (project zygos-prototype).
#   deploy/vercel.sh            build + deploy
#   deploy/vercel.sh --build    build only (then e.g. `cd deploy/vercel && vercel dev`)
# Committed in deploy/vercel/: app.py (entrypoint, fetches the model bundle into /tmp on cold start),
# vercel.json (maxDuration), .python-version. Everything else there is copied in here and gitignored.
# The ONNX models are never uploaded; set BUNDLE_URL in the Vercel project to use another release.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT/deploy/vercel"

rm -rf "$OUT/server" "$OUT/static" "$OUT/zygos" "$OUT/fetch_bundle.py" "$OUT/requirements.txt"
mkdir -p "$OUT/zygos"
cp -r "$ROOT/app/server" "$ROOT/app/static" "$OUT/"
cp "$ROOT/app/fetch_bundle.py" "$ROOT/app/requirements.txt" "$OUT/"
cp "$ROOT/src/zygos/__init__.py" "$OUT/zygos/"
cp -r "$ROOT/src/zygos/pair" "$OUT/zygos/"
find "$OUT" -name __pycache__ -type d -prune -exec rm -rf {} +
echo "built $OUT"

[ "${1:-}" = "--build" ] && exit 0
cd "$OUT"
[ -f .vercel/project.json ] || vercel link --yes --project zygos-prototype --scope "${VERCEL_SCOPE:-lucasbaburs-projects}"
vercel deploy --prod --yes

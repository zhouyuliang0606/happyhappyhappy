#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -f "packages/api/node_modules/better-sqlite3/build/Release/better_sqlite3.node" ]; then
  echo "[preflight] preparing API dependencies..."
  node scripts/setup-api.mjs
fi

python labs/vuln-site/server.py --port 8000 &
LAB_PID=$!
trap 'kill "$LAB_PID" 2>/dev/null || true' EXIT

echo "[preflight] lab: http://127.0.0.1:8000"
echo "[preflight] api: http://127.0.0.1:5090"
cd packages/api
npm run start

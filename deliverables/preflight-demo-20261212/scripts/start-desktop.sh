#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

echo "[preflight] building API..."
(cd packages/api && npm run build)

if [ ! -f "packages/desktop/node_modules/electron/dist/electron.exe" ] && [ ! -f "packages/desktop/node_modules/electron/dist/electron" ]; then
  echo "[preflight] installing Electron (mirror: npmmirror)..."
  (cd packages/desktop && ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/ npm install --no-audit --no-fund --registry=https://registry.npmjs.org)
fi

cd packages/desktop
npm start

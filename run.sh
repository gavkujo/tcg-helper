#!/usr/bin/env bash
# One-shot dev launcher: boots the Electron app, which boots the Vite frontend
# and the Python backend together. Closing the window keeps the app running
# in the tray; quit via the tray menu or Cmd-Q.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"

if [[ ! -x "$ROOT/backend/.venv/bin/python" ]]; then
  echo "[run] backend venv missing — first-time setup:"
  echo "      python3 -m venv backend/.venv"
  echo "      backend/.venv/bin/pip install -r backend/requirements.txt"
  exit 1
fi

if [[ ! -d "$ROOT/app/node_modules" ]]; then
  echo "[run] frontend deps missing — first-time setup:"
  echo "      ( cd app && npm install )"
  exit 1
fi

cd "$ROOT/app"
exec npm start

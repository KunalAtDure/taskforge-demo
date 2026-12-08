#!/usr/bin/env bash
# Start the backend (port 8000) and the frontend dev server (port 5173).
# If those ports are taken: TASKFORGE_API_PORT=8765 TASKFORGE_UI_PORT=5180 scripts/dev.sh
set -euo pipefail
cd "$(dirname "$0")/.."
export TASKFORGE_API_PORT="${TASKFORGE_API_PORT:-8000}"
export TASKFORGE_UI_PORT="${TASKFORGE_UI_PORT:-5173}"
trap 'kill 0' EXIT
(cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "$TASKFORGE_API_PORT") &
(cd frontend && npm run dev -- --host 127.0.0.1) &
sleep 2
echo
echo "TaskForge: http://127.0.0.1:$TASKFORGE_UI_PORT   (API: http://127.0.0.1:$TASKFORGE_API_PORT/docs)"
wait

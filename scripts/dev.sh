#!/usr/bin/env bash
# Start the backend (port 8000) and the frontend dev server (port 5173).
set -euo pipefail
cd "$(dirname "$0")/.."
trap 'kill 0' EXIT
(cd backend && .venv/bin/uvicorn app.main:app --port 8000) &
(cd frontend && npm run dev -- --host 127.0.0.1) &
sleep 2
echo
echo "TaskForge: http://127.0.0.1:5173   (API: http://127.0.0.1:8000/docs)"
wait

#!/usr/bin/env bash
# Production-style single process: the backend serves the built frontend on port 8000.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -d frontend/dist ]] || (cd frontend && npm run build)
echo "TaskForge: http://127.0.0.1:8000"
cd backend && exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000

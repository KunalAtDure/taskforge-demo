#!/usr/bin/env bash
# One-time local setup: dependencies, database, and the Ollama models the agents use.
# Usage: scripts/setup.sh [--light]   (--light pulls the smaller model set)
set -euo pipefail
cd "$(dirname "$0")/.."

need() { command -v "$1" >/dev/null 2>&1 || { echo "Missing: $1 ($2)"; exit 1; }; }
need git "https://git-scm.com"
need node "Node.js 22+"
need npm "comes with Node.js"
need python3.12 "Python 3.12" 2>/dev/null || need python3 "Python 3.12+"

echo "==> WorkBoard (target app) dependencies"
(cd demo-app && npm ci)
(cd demo-app && npm test --silent && npm run --silent typecheck && npm run --silent lint)
echo "    WorkBoard tests, typecheck and lint pass."
if (cd demo-app && npx --no-install vitest run acceptance >/dev/null 2>&1); then
  echo "    WARNING: acceptance tests already pass: the demo feature seems to exist already."
else
  echo "    Acceptance tests fail, as expected: the agents will build the feature."
fi

echo "==> Backend"
PY=$(command -v python3.12 || command -v python3)
if command -v uv >/dev/null 2>&1; then
  (cd backend && uv venv -q -p "$PY" .venv && uv pip install -q -p .venv/bin/python -e ".[dev]")
else
  (cd backend && "$PY" -m venv .venv && .venv/bin/pip install -q -e ".[dev]")
fi

echo "==> Frontend"
(cd frontend && npm ci && npm run build)

[[ -f .env ]] || { cp .env.example .env; echo "==> Created .env from .env.example: fill in GITHUB_REPO and credentials."; }

if command -v ollama >/dev/null 2>&1; then
  config=backend/agents.yaml
  [[ "${1:-}" == "--light" ]] && config=backend/agents.light.yaml
  echo "==> Pulling Ollama models from $config"
  grep -oE 'model: *"?[A-Za-z0-9._:-]+' "$config" | sed -E 's/model: *"?//' | sort -u | while read -r m; do
    echo "    ollama pull $m"; ollama pull "$m"
  done
else
  echo "==> Ollama not found. Install it from https://ollama.com, then re-run this script to pull the models."
fi

echo
echo "Done. Start TaskForge with: scripts/dev.sh"

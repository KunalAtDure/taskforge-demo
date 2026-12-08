"""Model bake-off: run the real factory on the demo issue with real models, but no GitHub writes.

Real: orchestrator, agents, model calls (Ollama Cloud or local, from .env), git worktree, npm tests,
acceptance tests, typecheck, lint, the scan, the fix loop, a commit and a push to a throwaway local remote.
Fake: GitHub (in memory, from the test suite). Each run gets its own temporary repo and database, so the
TaskForge database, the GitHub repository and issue #7 are untouched.

Usage (from backend/):  .venv/bin/python scripts/bakeoff.py --developer kimi-k2.7-code minimax-m3 --repeat 1
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app import config  # noqa: E402
from app.models import db as dbmod  # noqa: E402

REPO_ROOT = BACKEND.parent
DEMO_APP = REPO_ROOT / "demo-app"

# Ollama Cloud prices, USD per 1M tokens (input, output), from ollama.com/pricing on 2026-12-08.
# Cached-input discounts are ignored, so costs are an upper bound.
PRICES = {
    "gpt-oss:120b": (0.15, 0.60), "gpt-oss:20b": (0.07, 0.30), "minimax-m3": (0.60, 2.40), "minimax-m3.1-flash": (0.15, 0.60),
    "kimi-k2.7-code": (0.95, 4.00), "kimi-k2.6": (0.95, 4.00), "glm-5.4": (1.40, 4.40), "glm-5.3": (1.40, 4.40), "glm-5.3-flash": (0.15, 0.50),
    "gemma4:31b": (0.14, 0.40), "deepseek-v4.1-flash": (0.30, 1.20), "deepseek-v4-pro:0813": (1.32, 3.96), "mistral-large-4": (0.70, 2.10),
}


def git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def make_sandbox(root: Path) -> tuple[Path, Path]:
    clone, origin = root / "clone", root / "origin.git"
    clone.mkdir()
    shutil.copytree(DEMO_APP, clone / "demo-app", ignore=shutil.ignore_patterns("node_modules", "dist"))
    (clone / ".gitignore").write_text("node_modules\n")
    git(clone, "init", "-q", "-b", "main")
    git(clone, "add", "-A")
    git(clone, "-c", "user.name=bakeoff", "-c", "user.email=bakeoff@local", "commit", "-qm", "initial")
    git(root, "clone", "-q", "--bare", str(clone), str(origin))
    git(clone, "remote", "add", "origin", str(origin))
    git(clone, "fetch", "-q", "origin")
    os.symlink(DEMO_APP / "node_modules", clone / "demo-app" / "node_modules")
    return clone, origin


def use_settings(s: config.Settings) -> None:
    config.get_settings = lambda: s  # type: ignore[assignment]
    for mod in ("app.models.db", "app.agents.registry", "app.agents.runtime", "app.services.llm", "app.orchestrator.engine", "app.integrations.github"):
        module = __import__(mod, fromlist=["x"])
        if hasattr(module, "get_settings"):
            module.get_settings = lambda: s


async def one_run(label: str, overrides: dict[str, str], timeout: int) -> dict:
    from app.agents.registry import seed_agent_configs
    from app.models.db import AgentConfig, AgentExecution, Run, ToolCall, session
    from app.orchestrator.engine import Orchestrator
    from tests.conftest import FakeGitHub, priority_issue

    root = Path(tempfile.mkdtemp(prefix="taskforge-bakeoff-"))
    clone, origin = make_sandbox(root)
    s = config.Settings(  # .env still supplies OLLAMA_API_BASE / OLLAMA_API_KEY / AGENTS_CONFIG_PATH
        taskforge_mode="live", github_repo="acme/workboard", github_token="fake", github_app_id="", github_app_private_key_path="",
        target_repo_path=clone, data_dir=root / "data", git_remote_url=str(origin), run_timeout_seconds=timeout,
    )
    s.data_dir.mkdir(parents=True, exist_ok=True)
    s.worktrees_dir.mkdir(parents=True, exist_ok=True)
    use_settings(s)
    dbmod.init_db(f"sqlite:///{root / 'bakeoff.db'}")
    seed_agent_configs()
    with session() as db:
        for agent_id, model in overrides.items():
            db.get(AgentConfig, agent_id).model = model
        db.commit()
        models = {c.id: c.model for c in db.query(AgentConfig).all()}

    gh = FakeGitHub({7: priority_issue(7)})
    orch = Orchestrator(s, github=gh)  # real preflight: checks every model is available
    start = time.monotonic()
    run = await orch.start(7)
    await asyncio.wait_for(orch.tasks[run.id], timeout=timeout + 120)
    elapsed = time.monotonic() - start

    with session() as db:
        run = db.get(Run, run.id)
        execs = db.query(AgentExecution).filter_by(run_id=run.id).order_by(AgentExecution.id).all()
        dev_tools = db.query(ToolCall).filter_by(run_id=run.id, agent_id="developer").count()
        refused = db.query(ToolCall).filter_by(run_id=run.id, ok=False).filter(ToolCall.tool != "run_command").count()
        ctx = run.context or {}
        rows, cost = [], 0.0
        for e in execs:
            p_in, p_out = PRICES.get(e.model, (0.0, 0.0))
            c = e.prompt_tokens / 1e6 * p_in + e.completion_tokens / 1e6 * p_out
            cost += c
            secs = (e.finished_at - e.started_at).total_seconds() if e.finished_at and e.started_at else 0
            rows.append({"agent": e.agent_id, "attempt": e.attempt, "model": e.model, "status": e.status, "in": e.prompt_tokens, "out": e.completion_tokens, "secs": round(secs), "usd": round(c, 4), "error": (e.error or "")[:160]})
        result = {
            "label": label, "models": models, "state": run.state, "error": (run.error or "")[:300], "fix_attempts": run.fix_attempts,
            "seconds": round(elapsed), "tokens": run.tokens_total, "usd": round(cost, 3), "developer_tool_calls": dev_tools, "refused_tool_calls": refused,
            "verification_history": ctx.get("verification_history", []), "changed_files": ctx.get("changed_files", []),
            "pr_opened": bool(gh.pulls), "executions": rows, "sandbox": str(root),
        }
    return result


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--developer", nargs="+", required=True, help="developer models to compare")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--out", type=Path, default=Path(tempfile.gettempdir()) / "taskforge-bakeoff.jsonl")
    args = ap.parse_args()
    for model in args.developer:
        for i in range(1, args.repeat + 1):
            label = f"developer={model} #{i}"
            print(f"=== {label} started {time.strftime('%H:%M:%S')}", flush=True)
            try:
                r = await one_run(label, {"developer": model}, args.timeout)
            except Exception as e:  # keep going: one broken run must not hide the others
                r = {"label": label, "state": "harness_error", "error": f"{type(e).__name__}: {e}"[:300]}
            with args.out.open("a") as f:
                f.write(json.dumps(r) + "\n")
            print(f"=== {label}: {r['state']} fix_attempts={r.get('fix_attempts')} {r.get('seconds')}s tokens={r.get('tokens')} ~${r.get('usd')} {r.get('error', '')[:200]}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())

"""Test fixtures: an isolated database, a real git repository with the WorkBoard app, a scripted LLM and a fake GitHub."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

import pytest

from app import config
from app.models import db as dbmod
from app.services import llm as llm_mod
from app.services.llm import LLMError, LLMResult, ToolCallRequest

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_APP = REPO_ROOT / "demo-app"
FIXTURES = Path(__file__).parent / "fixtures"


def git(cwd: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=env).stdout


@pytest.fixture(autouse=True)
def _no_developer_env(monkeypatch):
    """LiteLLM loads the developer's .env into os.environ on import; keep it out of every test."""
    for name in [*(f.upper() for f in config.Settings.model_fields), "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY"]:
        monkeypatch.delenv(name, raising=False)
    # get_settings() would also read the .env file itself: tests that do not build settings get the defaults.
    defaults = config.Settings(_env_file=None)
    monkeypatch.setattr(config, "get_settings", lambda: defaults)
    for mod in ("app.models.db", "app.agents.registry", "app.agents.runtime", "app.services.llm", "app.orchestrator.engine", "app.api.routes", "app.projects"):
        module = __import__(mod, fromlist=["x"])
        if hasattr(module, "get_settings"):
            monkeypatch.setattr(module, "get_settings", lambda: defaults)
    # The API caches its projects and orchestrators: every test starts without them
    from app.api import routes

    monkeypatch.setattr(routes, "_projects", None)
    monkeypatch.setattr(routes, "_project_orchestrators", {})


@pytest.fixture
def settings(tmp_path, monkeypatch):
    """A repo clone with demo-app, a bare 'origin', and settings pointing at them."""
    origin = tmp_path / "origin.git"
    clone = tmp_path / "clone"
    clone.mkdir()
    shutil.copytree(DEMO_APP, clone / "demo-app", ignore=shutil.ignore_patterns("node_modules", "dist"))
    (clone / ".gitignore").write_text("node_modules\n")
    git(clone, "init", "-q", "-b", "main")
    git(clone, "add", "-A")
    git(clone, "commit", "-qm", "initial")
    git(tmp_path, "clone", "-q", "--bare", str(clone), str(origin))
    git(clone, "remote", "add", "origin", str(origin))
    git(clone, "fetch", "-q", "origin")
    os.symlink(DEMO_APP / "node_modules", clone / "demo-app" / "node_modules")

    s = config.Settings(
        _env_file=None,
        taskforge_mode="live",
        github_repo="acme/workboard",
        github_token="test-token",
        target_repo_path=clone,
        data_dir=tmp_path / "data",
        git_remote_url=str(origin),
        max_fix_attempts=2,
        run_timeout_seconds=600,
        command_timeout_seconds=180,
    )
    s.data_dir.mkdir(parents=True, exist_ok=True)
    s.worktrees_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(config, "get_settings", lambda: s)
    for mod in ("app.models.db", "app.agents.registry", "app.agents.runtime", "app.services.llm", "app.orchestrator.engine", "app.api.routes", "app.projects"):
        module = __import__(mod, fromlist=["x"])
        if hasattr(module, "get_settings"):
            monkeypatch.setattr(module, "get_settings", lambda: s)
    dbmod.init_db(f"sqlite:///{tmp_path / 'test.db'}")
    from app.agents.registry import seed_agent_configs

    seed_agent_configs()
    return s


class ScriptedLLM:
    """Replays scripted replies per agent. Each reply is a dict: {"content": str} or {"tools": [(name, args), ...]}."""

    def __init__(self) -> None:
        self.script: dict[str, deque[dict[str, Any]]] = defaultdict(deque)
        self.calls: list[dict[str, Any]] = []

    def add(self, agent: str, *replies: dict[str, Any]) -> None:
        self.script[agent].extend(replies)

    async def complete(self, *, provider, model, messages, tools=None, json_mode=False, temperature=0.1, agent_id=""):
        self.calls.append({"agent": agent_id, "provider": provider, "model": model, "messages": messages, "tools": [t["function"]["name"] for t in tools or []]})
        if not self.script[agent_id]:
            raise LLMError(f"Scripted LLM has no reply left for {agent_id}")
        reply = self.script[agent_id].popleft()
        if "error" in reply:
            raise LLMError(reply["error"])
        tool_calls = [ToolCallRequest(id=f"c{i}", name=n, arguments=a, raw_arguments=json.dumps(a)) for i, (n, a) in enumerate(reply.get("tools", []))]
        assistant: dict[str, Any] = {"role": "assistant", "content": reply.get("content", "")}
        if tool_calls:
            assistant["tool_calls"] = [{"id": t.id, "type": "function", "function": {"name": t.name, "arguments": t.raw_arguments}} for t in tool_calls]
        return LLMResult(
            content=reply.get("content", ""), tool_calls=tool_calls, model_called=f"{model}", provider=provider,
            prompt_tokens=120, completion_tokens=40, cost=0.0, duration_ms=5, assistant_message=assistant,
        )


@pytest.fixture
def scripted(monkeypatch):
    fake = ScriptedLLM()
    monkeypatch.setattr(llm_mod, "_client", fake)
    return fake


class FakeGitHub:
    """In-memory GitHub for orchestrator tests. Records every write."""

    def __init__(self, issues: dict[int, dict[str, Any]]):
        self.issues = issues
        self.comments: list[tuple[int, str]] = []
        self.pulls: list[dict[str, Any]] = []
        self.label_log: list[tuple[str, int, str]] = []
        from app.integrations.github import GitHubAuth

        self.auth = GitHubAuth(config.get_settings())
        self.repo = "acme/workboard"

    async def get_repo(self):
        return {"full_name": self.repo, "private": True, "default_branch": "main"}

    async def get_issue(self, n):
        return self.issues[n]

    async def list_issues(self, state="all"):
        return list(self.issues.values())

    async def git_token(self):
        return "test-token"

    async def comment(self, n, body):
        self.comments.append((n, body))
        return {}

    async def add_labels(self, n, names):
        for name in names:
            self.label_log.append(("add", n, name))
            if name not in [label["name"] for label in self.issues[n]["labels"]]:
                self.issues[n]["labels"].append({"name": name})

    async def remove_label(self, n, name):
        self.label_log.append(("remove", n, name))
        self.issues[n]["labels"] = [label for label in self.issues[n]["labels"] if label["name"] != name]

    async def update_issue(self, n, **fields):
        self.issues[n].update(fields)
        return self.issues[n]

    async def create_pull(self, title, body, head, base):
        pr = {"number": 100 + len(self.pulls), "title": title, "body": body, "head": head, "base": base, "html_url": f"https://github.com/acme/workboard/pull/{100 + len(self.pulls)}"}
        self.pulls.append(pr)
        return pr

    async def get_pull(self, n):
        return next(p for p in self.pulls if p["number"] == n)


def priority_issue(number: int = 7) -> dict[str, Any]:
    from app.services.board import build_body
    from app.services.seed import DEMO_ISSUES

    spec = next(i for i in DEMO_ISSUES if i.get("factory"))
    return {
        "number": number,
        "title": spec["title"],
        "state": "open",
        "body": build_body(spec["description"], spec["owner"], spec["due"], spec["criteria"], spec["extra"]),
        "labels": [{"name": "factory:ready"}, {"name": "status:todo"}, {"name": "priority:high"}],
        "html_url": f"https://github.com/acme/workboard/issues/{number}",
    }


def fixture_text(name: str) -> str:
    return (FIXTURES / "priority_filter" / name).read_text()

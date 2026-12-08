"""Git operations for the factory: one isolated worktree and branch per run. Never touches main."""

from __future__ import annotations

import base64
import os
import subprocess
from pathlib import Path


class GitError(RuntimeError):
    pass


def _git(cwd: Path, *args: str, env: dict[str, str] | None = None, timeout: int = 120) -> str:
    full_env = {"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", "/tmp"), "GIT_TERMINAL_PROMPT": "0"}
    full_env.update(env or {})
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout, env=full_env)
    if proc.returncode != 0:
        raise GitError(f"git {' '.join(args[:3])} failed: {proc.stderr.strip() or proc.stdout.strip()}")
    return proc.stdout


class GitRepo:
    def __init__(self, path: Path):
        self.path = Path(path)

    def is_repo(self) -> bool:
        try:
            _git(self.path, "rev-parse", "--git-dir")
            return True
        except (GitError, FileNotFoundError):
            return False

    def has_remote(self, name: str = "origin") -> bool:
        return name in _git(self.path, "remote").split()

    def fetch(self, token: str | None = None, remote_url: str | None = None, branch: str = "main") -> None:
        if remote_url:
            _git(self.path, *self._auth(token), "fetch", remote_url, f"+refs/heads/{branch}:refs/remotes/origin/{branch}")
        elif self.has_remote():
            _git(self.path, "fetch", "origin", branch)

    def base_ref(self, branch: str = "main") -> str:
        try:
            _git(self.path, "rev-parse", "--verify", f"origin/{branch}")
            return f"origin/{branch}"
        except GitError:
            return branch

    def add_worktree(self, worktree: Path, branch: str, base: str) -> None:
        worktree.parent.mkdir(parents=True, exist_ok=True)
        _git(self.path, "worktree", "add", "-B", branch, str(worktree), base)

    def remove_worktree(self, worktree: Path) -> None:
        try:
            _git(self.path, "worktree", "remove", "--force", str(worktree))
        except GitError:
            pass

    @staticmethod
    def _auth(token: str | None) -> list[str]:
        if not token:
            return []
        basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        return ["-c", f"http.extraHeader=Authorization: Basic {basic}"]

    @staticmethod
    def commit_all(worktree: Path, message: str, only_path: str) -> str:
        """Stage changes under only_path (the target app) and commit as the factory."""
        _git(worktree, "add", "--all", "--", only_path)
        status = _git(worktree, "status", "--porcelain")
        if not status.strip():
            raise GitError("Nothing to commit")
        env = {
            "GIT_AUTHOR_NAME": "TaskForge Factory",
            "GIT_AUTHOR_EMAIL": "taskforge-factory@users.noreply.github.com",
            "GIT_COMMITTER_NAME": "TaskForge Factory",
            "GIT_COMMITTER_EMAIL": "taskforge-factory@users.noreply.github.com",
        }
        _git(worktree, "commit", "-m", message, env=env)
        return _git(worktree, "rev-parse", "HEAD").strip()

    @classmethod
    def push(cls, worktree: Path, branch: str, remote_url: str, token: str | None) -> None:
        _git(worktree, *cls._auth(token), "push", "--force", remote_url, f"HEAD:refs/heads/{branch}", timeout=180)

    @staticmethod
    def diff(worktree: Path, base: str, path: str) -> str:
        _git(worktree, "add", "--intent-to-add", "--all", "--", path)
        return _git(worktree, "diff", base, "--", path)

    @staticmethod
    def changed_files(worktree: Path, base: str) -> list[str]:
        _git(worktree, "add", "--intent-to-add", "--all")
        out = _git(worktree, "diff", "--name-only", base)
        return [line for line in out.splitlines() if line.strip()]

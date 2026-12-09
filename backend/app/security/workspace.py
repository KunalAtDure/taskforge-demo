"""The only way agents touch code: a sandboxed view of the target app inside a run's worktree.

Guarantees:
- every path is resolved inside <worktree>/<target_app_dir>; absolute paths, '..' and symlink escapes are refused
- protected paths (acceptance tests, package manifests, CI config) cannot be written
- acceptance tests that belong to other issues are invisible: not listed, searched or readable
- commands are a fixed allow-list of argv vectors, never a shell, with a timeout
- commands run with a minimal environment: no API keys, no GitHub tokens
"""

from __future__ import annotations

import os
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from app.integrations.git import GitRepo

PROTECTED = ("acceptance/", "package.json", "package-lock.json", "node_modules/", ".github/", "eslint.config.js", "vite.config.ts", "tsconfig.json", "AGENTS.md")
HIDDEN = ("node_modules/", "dist/", ".git")
ACCEPTANCE_TEST = re.compile(r"^acceptance/.+\.test\.[jt]sx?$")
MAX_READ_BYTES = 60_000
MAX_OUTPUT_CHARS = 12_000


class WorkspaceError(ValueError):
    pass


@dataclass
class CommandResult:
    command: str
    exit_code: int
    output: str
    duration_ms: int

    @property
    def passed(self) -> bool:
        return self.exit_code == 0


class Workspace:
    def __init__(self, worktree: Path, app_dir: str, base_ref: str, timeout: int = 240):
        self.worktree = Path(worktree).resolve()
        self.app_dir = app_dir
        self.root = (self.worktree / app_dir).resolve()
        self.base_ref = base_ref
        self.timeout = timeout
        # The acceptance test this run's issue names. Other issues' tests stay out of sight, so agents
        # build only what their own issue asks for. None hides every acceptance test.
        self.own_acceptance: str | None = None

    # Paths
    def resolve(self, rel: str, *, for_write: bool = False) -> Path:
        rel = (rel or ".").strip().replace("\\", "/")
        if rel.startswith(f"{self.app_dir}/"):
            rel = rel[len(self.app_dir) + 1 :]
        if rel.startswith("/") or re.match(r"^[A-Za-z]:", rel):
            raise WorkspaceError(f"Absolute paths are not allowed: {rel}")
        if any(part == ".." for part in rel.split("/")):
            raise WorkspaceError(f"'..' is not allowed: {rel}")
        target = (self.root / rel).resolve()
        if target != self.root and self.root not in target.parents:
            raise WorkspaceError(f"Path escapes the workspace: {rel}")
        norm = target.relative_to(self.root).as_posix()
        if for_write and (any(norm == p.rstrip("/") or norm.startswith(p) for p in PROTECTED)):
            raise WorkspaceError(f"Protected path, read-only for agents: {norm}")
        if self.foreign_acceptance(norm):
            raise WorkspaceError(f"{norm} belongs to another issue; work only on this run's issue")
        return target

    def foreign_acceptance(self, norm: str) -> bool:
        return bool(ACCEPTANCE_TEST.match(norm)) and norm != self.own_acceptance

    def rel(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    # Read tools
    def list_files(self, path: str = ".") -> list[str]:
        base = self.resolve(path)
        if not base.is_dir():
            raise WorkspaceError(f"Not a directory: {path}")
        files = []
        for p in sorted(base.rglob("*")):
            r = self.rel(p)
            if p.is_file() and not any(r.startswith(h) or f"/{h}" in f"/{r}" for h in HIDDEN) and not self.foreign_acceptance(r):
                files.append(r)
        return files[:400]

    def read_file(self, path: str) -> str:
        target = self.resolve(path)
        if not target.is_file():
            raise WorkspaceError(f"File not found: {path}")
        data = target.read_bytes()[:MAX_READ_BYTES]
        return data.decode("utf-8", errors="replace")

    def search_code(self, pattern: str, path: str = "src") -> list[str]:
        if len(pattern) > 200:
            raise WorkspaceError("Pattern too long")
        try:
            rx = re.compile(pattern, re.IGNORECASE)
        except re.error:
            rx = re.compile(re.escape(pattern), re.IGNORECASE)
        hits = []
        for rel in self.list_files(path):
            try:
                for i, line in enumerate(self.read_file(rel).splitlines(), 1):
                    if rx.search(line):
                        hits.append(f"{rel}:{i}: {line.strip()[:200]}")
            except WorkspaceError:
                continue
            if len(hits) >= 100:
                break
        return hits

    # Write tools
    def write_file(self, path: str, content: str) -> str:
        target = self.resolve(path, for_write=True)
        if len(content) > 200_000:
            raise WorkspaceError("File too large")
        target.parent.mkdir(parents=True, exist_ok=True)
        existed = target.exists()
        target.write_text(content, encoding="utf-8")
        return f"{'Updated' if existed else 'Created'} {self.rel(target)} ({len(content.splitlines())} lines)"

    def replace_in_file(self, path: str, old: str, new: str) -> str:
        target = self.resolve(path, for_write=True)
        if not target.is_file():
            raise WorkspaceError(f"File not found: {path}")
        text = target.read_text(encoding="utf-8")
        count = text.count(old)
        if count == 0:
            raise WorkspaceError("The text to replace was not found. Read the file again and copy it exactly.")
        if count > 1:
            raise WorkspaceError(f"The text to replace appears {count} times; include more surrounding lines.")
        target.write_text(text.replace(old, new, 1), encoding="utf-8")
        return f"Edited {self.rel(target)}"

    # Allow-listed commands
    def _run(self, name: str, argv: list[str]) -> CommandResult:
        env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": os.environ.get("HOME", "/tmp"),
            "CI": "1",
            "NO_COLOR": "1",
            "FORCE_COLOR": "0",
        }
        start = time.monotonic()
        try:
            proc = subprocess.run(argv, cwd=self.root, capture_output=True, text=True, timeout=self.timeout, env=env)
            out, code = (proc.stdout + proc.stderr), proc.returncode
        except subprocess.TimeoutExpired:
            out, code = f"Timed out after {self.timeout}s", 124
        out = re.sub(r"\x1b\[[0-9;]*m", "", out)
        if len(out) > MAX_OUTPUT_CHARS:
            out = out[:2000] + "\n…\n" + out[-(MAX_OUTPUT_CHARS - 2000) :]
        return CommandResult(name, code, out, int((time.monotonic() - start) * 1000))

    def run_tests(self) -> CommandResult:
        return self._run("npm test", ["npm", "test", "--silent"])

    def run_acceptance(self, test_file: str) -> CommandResult:
        if not re.fullmatch(r"acceptance/[A-Za-z0-9_.-]+\.test\.tsx?", test_file):
            raise WorkspaceError(f"Not an acceptance test file: {test_file}")
        if not (self.root / test_file).is_file():
            raise WorkspaceError(f"Acceptance test file not found: {test_file}")
        return self._run(f"vitest {test_file}", ["npx", "--no-install", "vitest", "run", test_file])

    def run_typecheck(self) -> CommandResult:
        return self._run("npm run typecheck", ["npm", "run", "--silent", "typecheck"])

    def run_linter(self) -> CommandResult:
        return self._run("npm run lint", ["npm", "run", "--silent", "lint"])

    def git_status(self) -> str:
        files = GitRepo.changed_files(self.worktree, self.base_ref)
        return "\n".join(files) or "No changes"

    def git_diff(self) -> str:
        return GitRepo.diff(self.worktree, self.base_ref, self.app_dir)

    def changed_files(self) -> list[str]:
        return GitRepo.changed_files(self.worktree, self.base_ref)

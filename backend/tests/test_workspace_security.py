import os

import pytest

from app.security.scan import scan_change
from app.security.workspace import Workspace, WorkspaceError
from tests.conftest import git


@pytest.fixture
def ws(settings):
    return Workspace(settings.target_repo_path, "demo-app", "main", timeout=120)


@pytest.mark.parametrize("path", ["/etc/passwd", "../backend/app/main.py", "src/../../secrets", "C:/Windows"])
def test_paths_outside_the_app_are_refused(ws, path):
    with pytest.raises(WorkspaceError):
        ws.read_file(path)


@pytest.mark.parametrize("path", ["acceptance/priority-filter.test.tsx", "package.json", "package-lock.json", "vite.config.ts", "AGENTS.md", "node_modules/x.js"])
def test_protected_paths_are_read_only(ws, path):
    with pytest.raises(WorkspaceError, match="Protected|escapes"):
        ws.write_file(path, "x")


def test_symlink_escape_is_refused(ws, settings, tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("secret")
    os.symlink(outside, settings.target_repo_path / "demo-app" / "src" / "link.txt")
    with pytest.raises(WorkspaceError, match="escapes"):
        ws.read_file("src/link.txt")


def test_app_prefixed_paths_are_normalised(ws):
    assert "export function filterTasks" in ws.read_file("demo-app/src/lib/filterTasks.ts")


def test_replace_requires_a_unique_match(ws):
    with pytest.raises(WorkspaceError, match="not found"):
        ws.replace_in_file("src/App.tsx", "does not exist", "x")
    with pytest.raises(WorkspaceError, match="times"):
        ws.replace_in_file("src/App.tsx", "import", "x")


def test_acceptance_runner_only_accepts_acceptance_files(ws):
    with pytest.raises(WorkspaceError):
        ws.run_acceptance("src/App.test.tsx; rm -rf /")
    with pytest.raises(WorkspaceError):
        ws.run_acceptance("acceptance/missing.test.tsx")


def test_commands_run_without_secrets_in_the_environment(ws, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_should_not_leak")
    import subprocess

    seen = {}
    real = subprocess.run

    def spy(argv, **kw):
        seen["env"] = kw["env"]
        return real(["true"], **{k: v for k, v in kw.items() if k != "cwd"})

    monkeypatch.setattr(subprocess, "run", spy)
    ws.run_tests()
    assert "GITHUB_TOKEN" not in seen["env"] and set(seen["env"]) <= {"PATH", "HOME", "CI", "NO_COLOR", "FORCE_COLOR"}


def test_list_files_hides_node_modules(ws):
    files = ws.list_files(".")
    assert "src/App.tsx" in files and not any(f.startswith("node_modules") for f in files)


def test_scan_blocks_secrets_protected_paths_and_scope():
    diff = "+++ b/demo-app/src/x.ts\n+const key = 'ghp_" + "a" * 36 + "';\n+el.innerHTML = input;\n+it.only('x', () => {})\n"
    findings = scan_change(diff, ["demo-app/src/x.ts", "demo-app/acceptance/a.test.tsx", "backend/app/main.py"], "demo-app")
    rules = {f.rule for f in findings if f.blocking}
    assert {"Change outside the target app", "Protected path modified", "Possible secret: GitHub token", "Direct innerHTML assignment", "Skipped or focused test"} <= rules
    assert all(f.line == "[redacted]" for f in findings if f.rule.startswith("Possible secret"))


def test_scan_passes_a_clean_change():
    assert scan_change("+++ b/demo-app/src/a.ts\n+export const a = 1;\n", ["demo-app/src/a.ts"], "demo-app") == []


def test_worktree_never_touches_main(settings):
    from app.integrations.git import GitRepo

    repo = GitRepo(settings.target_repo_path)
    wt = settings.worktrees_dir / "t1"
    repo.add_worktree(wt, "factory/test", "main")
    (wt / "demo-app" / "src" / "new.ts").write_text("export const x = 1;\n")
    GitRepo.commit_all(wt, "test", "demo-app")
    assert "new.ts" not in git(settings.target_repo_path, "ls-tree", "-r", "--name-only", "main")
    assert "demo-app/src/new.ts" in git(settings.target_repo_path, "ls-tree", "-r", "--name-only", "factory/test")


def test_agents_see_only_their_own_issues_acceptance_tests(ws, settings):
    other = settings.target_repo_path / "demo-app" / "acceptance" / "other-feature.test.tsx"
    other.write_text("it('belongs to another issue', () => {});\n")
    own = "acceptance/priority-filter.test.tsx"
    ws.own_acceptance = own

    assert "describe" in ws.read_file(own)
    listed = ws.list_files("acceptance")
    assert own in listed
    assert "acceptance/other-feature.test.tsx" not in listed
    assert not any(h.startswith("acceptance/other-feature") for h in ws.search_code("belongs to another issue", "."))
    for path in ("acceptance/other-feature.test.tsx", "demo-app/acceptance/other-feature.test.tsx", "acceptance/./other-feature.test.tsx"):
        with pytest.raises(WorkspaceError, match="another issue"):
            ws.read_file(path)


def test_without_an_acceptance_file_every_acceptance_test_is_hidden(ws):
    assert ws.own_acceptance is None
    assert not [f for f in ws.list_files(".") if f.endswith(".test.tsx") and f.startswith("acceptance/")]
    with pytest.raises(WorkspaceError, match="another issue"):
        ws.read_file("acceptance/priority-filter.test.tsx")

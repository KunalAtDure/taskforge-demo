"""End-to-end orchestrator tests.

Real: git worktrees and branches, file edits through the restricted workspace, npm/vitest/tsc/eslint
runs, the bounded fix loop, commits and a push to a (local) remote.
Scripted: the model replies. Fake: GitHub (in memory).
"""

from __future__ import annotations

import asyncio
import json

import pytest
from pathlib import Path

from app.models.db import AgentExecution, Run, ToolCall, session
from app.orchestrator.engine import Orchestrator, StartError
from tests.conftest import FakeGitHub, fixture_text, git, priority_issue

REQ = {
    "summary": "Add a multi-select priority filter that combines with search, with an empty state.",
    "acceptance_criteria": ["Priority group with Low, Medium, High", "Filter by selected priorities", "Multiple selection", "Combines with search", "Empty state text", "Unit tests", "Conventions"],
    "assumptions": [],
    "ambiguities": [],
    "risks": ["Empty state wording must match exactly"],
    "ready_for_automation": True,
    "readiness_reason": "Clear, bounded front-end change with acceptance tests.",
}
PLAN = {
    "approach": "Extend filterTasks with priorities, add a PriorityFilter component, render an empty state in App.",
    "files_to_change": [
        {"path": "src/lib/filterTasks.ts", "change": "priorities filter"},
        {"path": "src/components/PriorityFilter.tsx", "change": "new component"},
        {"path": "src/App.tsx", "change": "state, filter and empty state"},
    ],
    "steps": ["Extend filterTasks", "Add PriorityFilter", "Wire into App", "Add unit tests"],
}
UNIT_TEST = """import { describe, expect, it } from 'vitest';
import { sampleTasks } from '../data/tasks';
import { filterTasks } from './filterTasks';

describe('filterTasks priorities', () => {
  it('keeps only selected priorities', () => {
    const result = filterTasks(sampleTasks, { query: '', priorities: ['low'] });
    expect(result.every((t) => t.priority === 'low')).toBe(true);
    expect(result.length).toBeGreaterThan(0);
  });
});
"""
QA_FIX = {"scenarios": [], "defects": [{"title": "Empty state missing", "detail": "No text when nothing matches"}], "recommendation": "fix_required"}
QA_OK = {"scenarios": [{"criterion": "Empty state text", "covered_by": "acceptance", "covered": True}], "recommendation": "ready"}
SEC_OK = {"findings": [], "recommendation": "approve", "summary": "No issues"}
RELEASE = {"pr_title": "Add priority filtering to the WorkBoard task list", "summary": "Adds a multi-select priority filter.", "reviewer_notes": ["Check the empty state wording"]}


def app_without_empty_state() -> str:
    full = fixture_text("App.tsx")
    return full.replace(
        """      {visible.length === 0 ? (
        <p className="empty-state">No tasks match your filters</p>
      ) : (
        <Board tasks={visible} />
      )}""",
        "      <Board tasks={visible} />",
    )


def script_happy_path_with_one_fix(scripted):
    scripted.add("analyst", {"content": json.dumps(REQ)})
    scripted.add(
        "architect",
        {"tools": [("read_file", {"path": "AGENTS.md"}), ("read_file", {"path": "src/App.tsx"})]},
        {"tools": [("finish", PLAN)]},
    )
    # Attempt 1: forgets the empty state -> acceptance test fails -> bounded fix loop
    scripted.add(
        "developer",
        {"tools": [("read_file", {"path": "src/lib/filterTasks.ts"})]},
        {"tools": [
            ("write_file", {"path": "src/lib/filterTasks.ts", "content": fixture_text("filterTasks.ts")}),
            ("write_file", {"path": "src/components/PriorityFilter.tsx", "content": fixture_text("PriorityFilter.tsx")}),
            ("write_file", {"path": "src/App.tsx", "content": app_without_empty_state()}),
            ("write_file", {"path": "src/lib/filterTasks.priority.test.ts", "content": UNIT_TEST}),
        ]},
        {"tools": [("run_tests", {})]},
        {"tools": [("finish", {"summary": "Priority filter added", "files_changed": ["src/App.tsx"], "tests_added": ["src/lib/filterTasks.priority.test.ts"]})]},
    )
    scripted.add("qa", {"content": json.dumps(QA_FIX)})
    scripted.add("security", {"content": json.dumps(SEC_OK)})
    # Attempt 2: fixes the empty state
    scripted.add(
        "developer",
        {"tools": [("replace_in_file", {"path": "src/App.tsx", "old": "      <Board tasks={visible} />", "new": "      {visible.length === 0 ? (\n        <p className=\"empty-state\">No tasks match your filters</p>\n      ) : (\n        <Board tasks={visible} />\n      )}"})]},
        {"tools": [("run_acceptance", {})]},
        {"tools": [("finish", {"summary": "Added the empty state", "files_changed": ["src/App.tsx"]})]},
    )
    scripted.add("qa", {"content": json.dumps(QA_OK)})
    scripted.add("security", {"content": json.dumps(SEC_OK)})
    scripted.add("release", {"content": json.dumps(RELEASE)})


async def wait_for(orch: Orchestrator, run_id: int, timeout: float = 400) -> Run:
    await asyncio.wait_for(orch.tasks[run_id], timeout=timeout)
    with session() as db:
        return db.get(Run, run_id)


async def test_full_run_with_real_fix_loop_creates_one_pr(settings, scripted):
    gh = FakeGitHub({7: priority_issue(7)})
    orch = Orchestrator(settings, github=gh)
    orch._preflight = _no_preflight  # Ollama is not reachable in CI; everything else is real
    script_happy_path_with_one_fix(scripted)

    run = await orch.start(7)
    run = await wait_for(orch, run.id)

    assert run.state == "pr_created", run.error
    assert run.fix_attempts == 1
    assert run.pr_number == 100

    # Each agent called its own configured model
    models = {c["agent"]: c["model"] for c in scripted.calls}
    assert models == {"analyst": "llama3.1:8b", "architect": "qwen2.5:14b", "developer": "qwen2.5-coder:14b", "qa": "mistral-nemo:12b", "security": "gemma3:12b", "release": "llama3.2:3b"}

    with session() as db:
        execs = db.query(AgentExecution).filter_by(run_id=run.id).order_by(AgentExecution.id).all()
        order = [(e.agent_id, e.attempt, e.status) for e in execs]
        tools = db.query(ToolCall).filter_by(run_id=run.id).all()
        ctx = db.get(Run, run.id).context
    assert order[:3] == [("analyst", 1, "completed"), ("architect", 1, "completed"), ("developer", 1, "completed")]
    assert ("developer", 2, "completed") in order and ("release", 1, "completed") in order
    assert all(e.models_called for e in execs)

    # Verification history shows the real failure then the real pass
    history = ctx["verification_history"]
    assert history[0]["passed"] is False and history[0]["checks"]["acceptance_tests"] is False
    assert history[1]["passed"] is True and all(history[1]["checks"].values())
    assert any(t.tool == "write_file" and t.ok for t in tools)
    assert any(t.tool == "run_command" and "vitest" in t.args["command"] for t in tools)

    # The branch was really pushed, the change is on it, main is untouched
    branch = run.branch
    files = git(Path(settings.git_remote_url), "ls-tree", "-r", "--name-only", branch)
    assert "demo-app/src/components/PriorityFilter.tsx" in files
    assert "demo-app/src/components/PriorityFilter.tsx" not in git(Path(settings.git_remote_url), "ls-tree", "-r", "--name-only", "main")
    assert "demo-app/acceptance/priority-filter.test.tsx" in files
    assert git(Path(settings.git_remote_url), "diff", "main", branch, "--stat", "--", "demo-app/acceptance") == ""

    # PR links the issue and says a human must approve; the issue stays open
    pr = gh.pulls[0]
    assert "Closes #7" in pr["body"] and "Human review and approval are required" in pr["body"]
    assert gh.issues[7]["state"] == "open"
    names = [label["name"] for label in gh.issues[7]["labels"]]
    assert "factory:review" in names and "factory:ready" not in names and "status:in-progress" in names


async def _no_preflight():
    return None


async def test_fix_loop_is_bounded_and_no_pr_is_created(settings, scripted):
    settings.max_fix_attempts = 1
    gh = FakeGitHub({7: priority_issue(7)})
    orch = Orchestrator(settings, github=gh)
    orch._preflight = _no_preflight
    scripted.add("analyst", {"content": json.dumps(REQ)})
    scripted.add("architect", {"tools": [("finish", PLAN)]})
    for _ in range(2):  # both attempts leave the acceptance tests failing
        scripted.add(
            "developer",
            {"tools": [("write_file", {"path": "src/lib/filterTasks.ts", "content": fixture_text("filterTasks.ts")})]},
            {"tools": [("finish", {"summary": "partial"})]},
        )
        scripted.add("qa", {"content": json.dumps(QA_FIX)})
        scripted.add("security", {"content": json.dumps(SEC_OK)})

    run = await orch.start(7)
    run = await wait_for(orch, run.id)

    assert run.state == "requires_human"
    assert "limit" in run.error
    assert gh.pulls == []
    names = [label["name"] for label in gh.issues[7]["labels"]]
    assert "factory:failed" in names and "factory:in-progress" not in names
    assert any("needs a human" in body for _, body in gh.comments)
    assert not scripted.script["release"]


async def test_protected_file_edit_is_refused_and_blocks_release(settings, scripted):
    gh = FakeGitHub({7: priority_issue(7)})
    orch = Orchestrator(settings, github=gh)
    orch._preflight = _no_preflight
    settings.max_fix_attempts = 0
    scripted.add("analyst", {"content": json.dumps(REQ)})
    scripted.add("architect", {"tools": [("finish", PLAN)]})
    scripted.add(
        "developer",
        {"tools": [("write_file", {"path": "acceptance/priority-filter.test.tsx", "content": "// gone"}), ("write_file", {"path": "../backend/app/main.py", "content": "x"})]},
        {"tools": [("write_file", {"path": "src/lib/filterTasks.ts", "content": fixture_text("filterTasks.ts")})]},
        {"tools": [("finish", {"summary": "tried"})]},
    )
    scripted.add("qa", {"content": json.dumps(QA_FIX)})
    scripted.add("security", {"content": json.dumps(SEC_OK)})

    run = await orch.start(7)
    run = await wait_for(orch, run.id)
    with session() as db:
        refused = [t for t in db.query(ToolCall).filter_by(run_id=run.id, tool="write_file").all() if not t.ok]
    assert len(refused) == 2
    assert "Protected path" in refused[0].result_summary and "'..' is not allowed" in refused[1].result_summary
    assert run.state == "requires_human" and gh.pulls == []


async def test_analyst_not_ready_stops_for_a_human(settings, scripted):
    gh = FakeGitHub({7: priority_issue(7)})
    orch = Orchestrator(settings, github=gh)
    orch._preflight = _no_preflight
    scripted.add("analyst", {"content": json.dumps({**REQ, "ready_for_automation": False, "readiness_reason": "Unclear scope", "ambiguities": ["Which board?"]})})
    run = await orch.start(7)
    run = await wait_for(orch, run.id)
    assert run.state == "requires_human" and "Unclear scope" in run.error
    assert not scripted.script["architect"] and gh.pulls == []


async def test_model_failure_is_reported_not_swapped(settings, scripted):
    gh = FakeGitHub({7: priority_issue(7)})
    orch = Orchestrator(settings, github=gh)
    orch._preflight = _no_preflight
    scripted.add("analyst", {"error": "ollama/llama3.1:8b call failed: connection refused"})
    run = await orch.start(7)
    run = await wait_for(orch, run.id)
    assert run.state == "requires_human"
    assert "connection refused" in run.error
    assert [c["model"] for c in scripted.calls] == ["llama3.1:8b"]


async def test_ineligible_issue_is_refused(settings, scripted):
    issue = priority_issue(7)
    issue["labels"] = [{"name": "status:todo"}]
    orch = Orchestrator(settings, github=FakeGitHub({7: issue}))
    orch._preflight = _no_preflight
    with pytest.raises(StartError, match="factory:ready"):
        await orch.start(7)


async def test_cancellation_stops_the_run(settings, scripted):
    gh = FakeGitHub({7: priority_issue(7)})
    orch = Orchestrator(settings, github=gh)
    orch._preflight = _no_preflight
    scripted.add("analyst", {"content": json.dumps(REQ)})
    gate = asyncio.Event()
    original = scripted.complete

    async def slow(**kwargs):
        if kwargs.get("agent_id") == "architect":
            await gate.wait()
        return await original(**kwargs)

    scripted.complete = slow  # type: ignore[method-assign]
    scripted.add("architect", {"tools": [("finish", PLAN)]})
    run = await orch.start(7)
    for _ in range(200):
        await asyncio.sleep(0.05)
        with session() as db:
            if db.get(Run, run.id).state == "planning":
                break
    orch.cancel(run.id)
    gate.set()
    run = await wait_for(orch, run.id)
    assert run.state == "cancelled" and gh.pulls == []

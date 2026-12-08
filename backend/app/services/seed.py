"""Seed the demonstration issues and labels in the configured repository (idempotent by title)."""

from __future__ import annotations

from typing import Any

from app.integrations.github import GitHubClient
from app.services import labels
from app.services.board import build_body

PRIORITY_FILTER_CRITERIA = [
    "Add a priority filter to the task board: a group labelled \"Priority\" with one checkbox each for Low, Medium and High, none checked by default",
    "Checking a priority shows only tasks with that priority",
    "More than one priority can be selected at once; clearing all shows every task",
    "The filter combines with the existing search (both must match)",
    "When no task matches, show the text \"No tasks match your filters\"",
    "Add automated unit tests for the filtering logic",
    "Keep existing UI conventions (React function components, plain CSS in App.css)",
]

DEMO_ISSUES: list[dict[str, Any]] = [
    {"title": "Build the initial Kanban board", "status": "completed", "priority": "high", "owner": "Priya", "due": "2026-11-20",
     "description": "Three columns (To Do, In Progress, Completed) with task cards.", "criteria": ["Cards appear in the column of their status", "Each card shows title, priority, owner and due date"]},
    {"title": "Add task creation and editing", "status": "completed", "priority": "high", "owner": "Arjun", "due": "2026-11-25",
     "description": "Create and edit tasks from the board.", "criteria": ["Create a task with title, description, priority, owner and due date", "Edit any field of an existing task"]},
    {"title": "Add task status management", "status": "completed", "priority": "medium", "owner": "Meera", "due": "2026-11-28",
     "description": "Move tasks between To Do, In Progress and Completed.", "criteria": ["Status changes move the card", "Completed tasks show their completion date"]},
    {"title": "Add task search", "status": "completed", "priority": "medium", "owner": "Sana", "due": "2026-12-02",
     "description": "Free-text search across title, description and owner.", "criteria": ["Search is case-insensitive", "Results update as you type"]},
    {"title": "Improve task activity history", "status": "in-progress", "priority": "medium", "owner": "Kunal", "due": "2026-12-12",
     "description": "Show who changed what and when on each task.", "criteria": ["Show label, status and comment events with time and actor"]},
    {"title": "Add GitHub issue synchronisation", "status": "in-progress", "priority": "high", "owner": "Arjun", "due": "2026-12-15",
     "description": "Keep WorkBoard tasks in sync with GitHub issues.", "criteria": ["Board reflects issue state and labels within one refresh"]},
    {"title": "Add priority filtering to the WorkBoard task list", "status": "todo", "priority": "high", "owner": "Priya", "due": "2026-12-18", "factory": True,
     "description": "Team leads want to focus on high-priority work. Add a priority filter to the WorkBoard task list.",
     "criteria": PRIORITY_FILTER_CRITERIA,
     "extra": "Acceptance tests: `acceptance/priority-filter.test.tsx` (written by the reviewer; agents must not modify it)\n\n## Out of scope\nNo new packages, no changes to the task data model, no backend changes."},
    {"title": "Add due-date indicators", "status": "todo", "priority": "low", "owner": "Meera", "due": "2026-12-23",
     "description": "Highlight overdue tasks and tasks due within two days.", "criteria": ["Overdue tasks show a red due date", "Tasks due within 2 days show an amber due date"]},
]


async def seed(gh: GitHubClient) -> dict[str, Any]:
    for name, (color, description) in labels.LABELS.items():
        await gh.ensure_label(name, color, description)
    existing = {i["title"]: i for i in await gh.list_issues("all")}
    created, skipped = [], []
    for spec in DEMO_ISSUES:
        if spec["title"] in existing:
            skipped.append(existing[spec["title"]]["number"])
            continue
        status_label = {"todo": "status:todo", "in-progress": "status:in-progress", "completed": "status:done"}[spec["status"]]
        issue_labels = [status_label, f"priority:{spec['priority']}"] + (["factory:ready"] if spec.get("factory") else [])
        body = build_body(spec["description"], spec["owner"], spec["due"], spec["criteria"], spec.get("extra", ""))
        issue = await gh.create_issue(spec["title"], body, issue_labels)
        if spec["status"] == "completed":
            await gh.update_issue(issue["number"], state="closed", state_reason="completed")
        created.append(issue["number"])
    return {"created": created, "skipped": skipped, "labels": len(labels.LABELS)}

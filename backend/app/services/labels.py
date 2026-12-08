"""Label policy: one place that defines how labels move through the issue lifecycle."""

from __future__ import annotations

from typing import Any

from app.integrations.github import GitHubClient

LABELS: dict[str, tuple[str, str]] = {
    "status:todo": ("1D76DB", "WorkBoard: To Do"),
    "status:in-progress": ("FBCA04", "WorkBoard: In Progress"),
    "status:done": ("0E8A16", "WorkBoard: Completed"),
    "priority:high": ("B60205", "High priority"),
    "priority:medium": ("D93F0B", "Medium priority"),
    "priority:low": ("C2E0C6", "Low priority"),
    "factory:ready": ("5319E7", "Eligible for the software factory"),
    "factory:in-progress": ("7057FF", "The factory is working on this issue"),
    "factory:review": ("0052CC", "Factory opened a pull request; waiting for human review"),
    "factory:failed": ("E11D21", "Factory stopped; a human must take over"),
}

STATUS_LABELS = ("status:todo", "status:in-progress", "status:done")
FACTORY_LABELS = ("factory:ready", "factory:in-progress", "factory:review", "factory:failed")


def label_names(issue: dict[str, Any]) -> list[str]:
    return [label["name"] if isinstance(label, dict) else str(label) for label in issue.get("labels", [])]


def board_status(issue: dict[str, Any]) -> str:
    """To Do: open + status:todo (or no status). In Progress: open + status:in-progress. Completed: closed."""
    if issue.get("state") == "closed":
        return "completed"
    return "in-progress" if "status:in-progress" in label_names(issue) else "todo"


async def _swap(gh: GitHubClient, number: int, add: list[str], remove: list[str]) -> None:
    for label in remove:
        await gh.remove_label(number, label)
    if add:
        await gh.add_labels(number, add)


async def on_factory_started(gh: GitHubClient, number: int) -> None:
    await _swap(gh, number, add=["factory:in-progress", "status:in-progress"], remove=["factory:ready", "factory:failed", "status:todo"])


async def on_pr_created(gh: GitHubClient, number: int) -> None:
    # The issue stays open: it closes only when a human merges the PR ("Closes #N").
    await _swap(gh, number, add=["factory:review"], remove=["factory:in-progress"])


async def on_factory_failed(gh: GitHubClient, number: int) -> None:
    await _swap(gh, number, add=["factory:failed", "status:todo"], remove=["factory:in-progress", "status:in-progress"])


async def set_board_status(gh: GitHubClient, issue: dict[str, Any], status: str) -> dict[str, Any]:
    number = issue["number"]
    target = {"todo": "status:todo", "in-progress": "status:in-progress", "completed": "status:done"}[status]
    await _swap(gh, number, add=[target], remove=[label for label in STATUS_LABELS if label != target])
    state = "closed" if status == "completed" else "open"
    if issue.get("state") != state:
        return await gh.update_issue(number, state=state)
    return await gh.get_issue(number)

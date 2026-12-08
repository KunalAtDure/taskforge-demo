"""WorkBoard: business tasks backed by GitHub issues (the source of truth). No mock fallback."""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from app.integrations.github import GitHubClient
from app.services import labels

META_RE = re.compile(r"^\*\*(Owner|Due):\*\*\s*(.+?)\s*$", re.MULTILINE)
SECTION_RE = re.compile(r"^##\s+Acceptance criteria\s*$(.*?)(?=^##\s|\Z)", re.MULTILINE | re.DOTALL | re.IGNORECASE)
ACCEPTANCE_FILE_RE = re.compile(r"^Acceptance tests?:.*$", re.MULTILINE | re.IGNORECASE)


def parse_body(body: str | None) -> dict[str, Any]:
    body = body or ""
    meta = {k.lower(): v for k, v in META_RE.findall(body)}
    criteria: list[str] = []
    section = SECTION_RE.search(body)
    if section:
        for line in section.group(1).splitlines():
            m = re.match(r"^\s*(?:[-*]|\d+\.)\s*(?:\[[ xX]\]\s*)?(.+)$", line)
            if m:
                criteria.append(m.group(1).strip())
    description = SECTION_RE.sub("", body)
    description = META_RE.sub("", description)
    description = re.sub(r"\n{3,}", "\n\n", ACCEPTANCE_FILE_RE.sub("", description)).strip()
    return {"owner": meta.get("owner", ""), "due_date": meta.get("due", ""), "acceptance_criteria": criteria, "description": description}


def build_body(description: str, owner: str = "", due_date: str = "", acceptance_criteria: list[str] | None = None, extra: str = "") -> str:
    parts = [description.strip()]
    meta = []
    if owner:
        meta.append(f"**Owner:** {owner}")
    if due_date:
        meta.append(f"**Due:** {due_date}")
    if meta:
        parts.append("\n".join(meta))
    if acceptance_criteria:
        parts.append("## Acceptance criteria\n" + "\n".join(f"- [ ] {c}" for c in acceptance_criteria))
    if extra:
        parts.append(extra.strip())
    return "\n\n".join(p for p in parts if p)


def to_task(issue: dict[str, Any]) -> dict[str, Any]:
    names = labels.label_names(issue)
    parsed = parse_body(issue.get("body"))
    priority = next((n.split(":", 1)[1] for n in names if n.startswith("priority:")), "medium")
    factory = next((n.split(":", 1)[1] for n in names if n.startswith("factory:")), None)
    owner = parsed["owner"] or ((issue.get("assignee") or {}).get("login") or "")
    due = parsed["due_date"]
    overdue = False
    try:
        overdue = bool(due) and issue["state"] == "open" and date.fromisoformat(due) < date.today()
    except ValueError:
        pass
    return {
        "number": issue["number"],
        "title": issue["title"],
        "status": labels.board_status(issue),
        "priority": priority,
        "labels": names,
        "factory": factory,
        "owner": owner,
        "due_date": due,
        "overdue": overdue,
        "description": parsed["description"],
        "acceptance_criteria": parsed["acceptance_criteria"],
        "url": issue.get("html_url"),
        "created_at": issue.get("created_at"),
        "updated_at": issue.get("updated_at"),
        "closed_at": issue.get("closed_at"),
        "comments": issue.get("comments", 0),
    }


def metrics(tasks: list[dict[str, Any]]) -> dict[str, Any]:
    by_status = {s: sum(t["status"] == s for t in tasks) for s in ("todo", "in-progress", "completed")}
    by_priority = {p: sum(t["priority"] == p and t["status"] != "completed" for t in tasks) for p in ("high", "medium", "low")}
    total = len(tasks)
    return {
        "total": total,
        "by_status": by_status,
        "open_by_priority": by_priority,
        "overdue": sum(t["overdue"] for t in tasks),
        "completion_rate": round(by_status["completed"] / total * 100) if total else 0,
        "factory_eligible": sum(t["factory"] == "ready" for t in tasks),
    }


async def list_tasks(gh: GitHubClient) -> list[dict[str, Any]]:
    return [to_task(i) for i in await gh.list_issues("all")]


async def activity(gh: GitHubClient, number: int) -> list[dict[str, Any]]:
    events = await gh.timeline(number)
    out = []
    for e in events:
        kind = e.get("event")
        actor = (e.get("actor") or e.get("user") or {}).get("login", "")
        ts = e.get("created_at") or e.get("submitted_at") or ""
        if kind == "labeled":
            text = f"added label {e['label']['name']}"
        elif kind == "unlabeled":
            text = f"removed label {e['label']['name']}"
        elif kind == "commented":
            text = "commented: " + (e.get("body") or "").strip().split("\n")[0][:140]
        elif kind in ("closed", "reopened"):
            text = kind
        elif kind == "cross-referenced":
            src = (e.get("source") or {}).get("issue") or {}
            text = f"referenced in {'PR' if src.get('pull_request') else 'issue'} #{src.get('number')}: {src.get('title', '')}"
        elif kind == "renamed":
            text = f"renamed to “{e.get('rename', {}).get('to', '')}”"
        else:
            continue
        out.append({"ts": ts, "actor": actor, "kind": kind, "text": text})
    return out

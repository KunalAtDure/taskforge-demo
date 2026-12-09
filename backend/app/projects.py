"""Projects: the applications the factory builds. Each has its own repository, local clone and app folder.

Every repository-specific value reaches the run engine through Settings, so a project is simply a copy of the
settings with its own repository fields; each project gets its own Orchestrator (one run at a time per project,
projects run side by side).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from app.config import REPO_ROOT, Settings, get_settings

PRIMARY_ID = "workboard"


@dataclass(frozen=True)
class Project:
    id: str
    name: str
    description: str
    app_url: str
    settings: Settings

    @property
    def repo(self) -> str:
        return self.settings.github_repo

    @property
    def primary(self) -> bool:
        return self.id == PRIMARY_ID


def load_projects(settings: Settings | None = None) -> list[Project]:
    s = settings or get_settings()
    primary = Project(PRIMARY_ID, "WorkBoard", "Team task board", "", s)
    path = s.projects_config_path
    if not path or not Path(path).is_file():
        return [primary]
    entries = (yaml.safe_load(Path(path).read_text()) or {}).get("projects") or []
    projects: list[Project] = []
    for e in entries:
        pid = str(e["id"])
        if pid == PRIMARY_ID:
            # The primary project keeps GITHUB_REPO / TARGET_REPO_PATH / TARGET_APP_DIR from the environment.
            projects.append(Project(pid, e.get("name", primary.name), e.get("description", primary.description), e.get("app_url", ""), s))
            continue
        repo_path = Path(e["path"]).expanduser()
        if not repo_path.is_absolute():
            repo_path = (REPO_ROOT / repo_path).resolve()
        ps = s.model_copy(update={
            "github_repo": e["repo"],
            "target_repo_path": repo_path,
            "target_app_dir": e.get("app_dir", "app"),
            "github_base_branch": e.get("base_branch", "main"),
            "git_remote_url": e.get("git_remote_url", ""),
        })
        projects.append(Project(pid, e["name"], e.get("description", ""), e.get("app_url", ""), ps))
    if not any(p.primary for p in projects):
        projects.insert(0, primary)
    return projects

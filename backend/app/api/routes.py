from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from app.agents.registry import all_agents
from app.api.schemas import AgentUpdate, RunStart, TaskCreate, TaskUpdate
from app.config import get_settings
from app.integrations.git import GitRepo
from app.integrations.github import GitHubClient, GitHubError
from app.models.db import AgentConfig, AgentExecution, Event, Run, ToolCall, session
from app.orchestrator.engine import Orchestrator, StartError
from app.orchestrator.states import ACTIVE
from app.projects import PRIMARY_ID, Project, load_projects
from app.services import board, labels, seed
from app.services.events import bus, serialize_event
from app.services.llm import PROVIDERS, model_available, provider_status

router = APIRouter(prefix="/api")
_orchestrator: Orchestrator | None = None  # the primary project's (WorkBoard)
_project_orchestrators: dict[str, Orchestrator] = {}
_projects: list[Project] | None = None


def projects() -> list[Project]:
    global _projects
    if _projects is None:
        _projects = load_projects(get_settings())
    return _projects


def get_project(project_id: str | None) -> Project:
    pid = project_id or PRIMARY_ID
    for p in projects():
        if p.id == pid:
            return p
    raise HTTPException(404, f"Unknown project '{pid}'")


def orchestrator(project_id: str | None = None) -> Orchestrator:
    """One orchestrator per project: each allows one run at a time, and projects run side by side."""
    global _orchestrator
    p = get_project(project_id)
    if p.primary:
        if _orchestrator is None:
            _orchestrator = Orchestrator(p.settings, project_id=p.id)
        return _orchestrator
    if p.id not in _project_orchestrators:
        _project_orchestrators[p.id] = Orchestrator(p.settings, project_id=p.id)
    return _project_orchestrators[p.id]


def github(project_id: str | None = None) -> GitHubClient:
    return orchestrator(project_id).github


def _gh_error(e: GitHubError) -> HTTPException:
    return HTTPException(status_code=502, detail=str(e))


def require_github(project_id: str | None = None) -> GitHubClient:
    if not get_project(project_id).settings.github_configured:
        raise HTTPException(status_code=409, detail="GitHub is not configured. Set GITHUB_REPO and GitHub App or token credentials, then restart.")
    return github(project_id)


# Health and readiness
@router.get("/health")
def health() -> dict[str, Any]:
    return {"ok": True, "mode": get_settings().taskforge_mode}


async def _project_readiness(p: Project) -> dict[str, Any]:
    s = p.settings
    gh_client = github(p.id)
    gh: dict[str, Any] = {"configured": s.github_configured, "repo": s.github_repo, "auth": gh_client.auth.kind, "connected": False, "detail": ""}
    if s.github_configured:
        try:
            repo = await gh_client.get_repo()
            gh.update(connected=True, detail=f"Connected to {repo['full_name']} ({'private' if repo['private'] else 'public'})", default_branch=repo.get("default_branch"))
        except GitHubError as e:
            gh["detail"] = str(e)
    else:
        gh["detail"] = "Set GITHUB_REPO and GITHUB_APP_ID + GITHUB_APP_PRIVATE_KEY_PATH (or GITHUB_TOKEN)."
    workspace = {
        "repo_path": str(s.target_repo_path),
        "is_git_repo": GitRepo(s.target_repo_path).is_repo(),
        "app_dir": s.target_app_dir,
        "dependencies_installed": (s.target_repo_path / s.target_app_dir / "node_modules").is_dir(),
    }
    return {"github": gh, "workspace": workspace, "ok": gh["connected"] and workspace["is_git_repo"] and workspace["dependencies_installed"]}


@router.get("/readiness")
async def readiness() -> dict[str, Any]:
    s = get_settings()
    checks = await asyncio.gather(*(_project_readiness(p) for p in projects()))
    providers = await provider_status()
    agents = []
    for cfg in all_agents():
        ok, why = model_available(providers, cfg.provider, cfg.model)
        agents.append({"id": cfg.id, "name": cfg.name, "provider": cfg.provider, "model": cfg.model, "enabled": cfg.enabled, "available": ok and cfg.enabled, "detail": why if cfg.enabled else "disabled"})
    agents_ok = all(a["available"] for a in agents)
    live = s.taskforge_mode == "live"
    project_rows = [
        {"id": p.id, "name": p.name, "repo": p.repo, "app_url": p.app_url, **c, "ready": (c["ok"] and agents_ok) if live else p.primary}
        for p, c in zip(projects(), checks)
    ]
    primary = project_rows[0]
    return {
        "mode": s.taskforge_mode,
        "github": primary["github"],
        "workspace": primary["workspace"],
        "projects": project_rows,
        "providers": providers,
        "agents": agents,
        "ready": all(r["ready"] for r in project_rows) if live else True,
        "limits": {
            "max_fix_attempts": s.max_fix_attempts,
            "run_timeout_seconds": s.run_timeout_seconds,
            "run_token_budget": s.run_token_budget,
            "developer_max_steps": s.developer_max_steps,
            "architect_max_steps": s.architect_max_steps,
            "llm_max_concurrency": s.llm_max_concurrency,
        },
    }


# WorkBoard (GitHub issues)
@router.get("/board")
async def get_board(project: str | None = None) -> dict[str, Any]:
    gh = require_github(project)
    try:
        tasks = await board.list_tasks(gh)
    except GitHubError as e:
        raise _gh_error(e) from e
    return {"source": f"github:{gh.repo}", "tasks": tasks, "metrics": board.metrics(tasks)}


@router.get("/board/tasks/{number}")
async def get_task(number: int, project: str | None = None) -> dict[str, Any]:
    gh = require_github(project)
    try:
        issue = await gh.get_issue(number)
        return {"task": board.to_task(issue), "activity": await board.activity(gh, number)}
    except GitHubError as e:
        raise _gh_error(e) from e


@router.post("/board/tasks")
async def create_task(body: TaskCreate, project: str | None = None) -> dict[str, Any]:
    gh = require_github(project)
    status_label = {"todo": "status:todo", "in-progress": "status:in-progress", "completed": "status:done"}[body.status]
    try:
        issue = await gh.create_issue(body.title, board.build_body(body.description, body.owner, body.due_date, body.acceptance_criteria), [status_label, f"priority:{body.priority}"])
        if body.status == "completed":
            issue = await gh.update_issue(issue["number"], state="closed")
    except GitHubError as e:
        raise _gh_error(e) from e
    return board.to_task(issue)


@router.patch("/board/tasks/{number}")
async def update_task(number: int, body: TaskUpdate, project: str | None = None) -> dict[str, Any]:
    gh = require_github(project)
    try:
        issue = await gh.get_issue(number)
        current = board.to_task(issue)
        fields: dict[str, Any] = {}
        if body.title is not None:
            fields["title"] = body.title
        if any(v is not None for v in (body.description, body.owner, body.due_date, body.acceptance_criteria)):
            keep = "\n".join(line for line in (issue.get("body") or "").splitlines() if line.lower().startswith("acceptance test"))
            fields["body"] = board.build_body(
                body.description if body.description is not None else current["description"],
                body.owner if body.owner is not None else current["owner"],
                body.due_date if body.due_date is not None else current["due_date"],
                body.acceptance_criteria if body.acceptance_criteria is not None else current["acceptance_criteria"],
                keep,
            )
        if fields:
            issue = await gh.update_issue(number, **fields)
        if body.priority is not None and body.priority != current["priority"]:
            for p in ("high", "medium", "low"):
                await gh.remove_label(number, f"priority:{p}")
            await gh.add_labels(number, [f"priority:{body.priority}"])
        if body.status is not None and body.status != current["status"]:
            issue = await labels.set_board_status(gh, issue, body.status)
        issue = await gh.get_issue(number)
    except GitHubError as e:
        raise _gh_error(e) from e
    return board.to_task(issue)


@router.post("/github/seed")
async def seed_github(project: str | None = None) -> dict[str, Any]:
    if not get_project(project).primary:
        raise HTTPException(409, "The demo issues are for the WorkBoard project")
    gh = require_github(project)
    try:
        return await seed.seed(gh)
    except GitHubError as e:
        raise _gh_error(e) from e


@router.get("/github/issues")
async def factory_issues(project: str | None = None) -> dict[str, Any]:
    gh = require_github(project)
    try:
        tasks = await board.list_tasks(gh)
    except GitHubError as e:
        raise _gh_error(e) from e
    open_tasks = [t for t in tasks if t["status"] != "completed"]
    return {"issues": open_tasks, "eligible": [t["number"] for t in open_tasks if "factory:ready" in t["labels"]]}


# Agents
def _agent_stats() -> dict[str, dict[str, Any]]:
    stats: dict[str, dict[str, Any]] = {}
    with session() as db:
        for ex in db.query(AgentExecution).filter(AgentExecution.simulated.is_(False)):
            s = stats.setdefault(ex.agent_id, {"executions": 0, "completed": 0, "failed": 0, "tokens": 0, "seconds": 0.0})
            s["executions"] += 1
            s["completed"] += ex.status == "completed"
            s["failed"] += ex.status in ("failed", "requires_human")
            s["tokens"] += ex.prompt_tokens + ex.completion_tokens
            if ex.finished_at and ex.started_at:
                s["seconds"] += (ex.finished_at - ex.started_at).total_seconds()
    for s in stats.values():
        s["avg_seconds"] = round(s["seconds"] / s["executions"], 1) if s["executions"] else 0
    return stats


@router.get("/agents")
async def list_agents() -> dict[str, Any]:
    providers = await provider_status()
    stats = _agent_stats()
    out = []
    from app.agents.definitions import INSTRUCTIONS

    for cfg in all_agents():
        ok, why = model_available(providers, cfg.provider, cfg.model)
        out.append({
            "id": cfg.id, "name": cfg.name, "role": cfg.role, "provider": cfg.provider, "model": cfg.model,
            "enabled": cfg.enabled, "temperature": cfg.temperature, "available": ok, "availability_detail": why,
            "instructions": INSTRUCTIONS[cfg.id], "stats": stats.get(cfg.id, {"executions": 0, "completed": 0, "failed": 0, "tokens": 0, "avg_seconds": 0}),
        })
    return {"agents": out, "providers": {k: {"label": v["label"], **providers[k]} for k, v in PROVIDERS.items()}}


@router.put("/agents/{agent_id}")
def update_agent(agent_id: str, body: AgentUpdate) -> dict[str, Any]:
    with session() as db:
        if db.query(Run).filter(Run.state.in_(ACTIVE)).count():
            raise HTTPException(409, "Cannot change agent models while a run is active")
        cfg = db.get(AgentConfig, agent_id)
        if cfg is None:
            raise HTTPException(404, "Unknown agent")
        for field, value in body.model_dump(exclude_none=True).items():
            setattr(cfg, field, value.strip() if isinstance(value, str) else value)
        db.commit()
        return {"id": cfg.id, "provider": cfg.provider, "model": cfg.model, "enabled": cfg.enabled, "temperature": cfg.temperature}


# Runs
def _run_summary(run: Run) -> dict[str, Any]:
    duration = (run.finished_at - run.started_at).total_seconds() if run.finished_at else None
    return {
        "id": run.id, "project": run.project or PRIMARY_ID, "issue_number": run.issue_number, "issue_title": run.issue_title, "mode": run.mode, "state": run.state,
        "branch": run.branch, "pr_number": run.pr_number, "pr_url": run.pr_url, "error": run.error, "fix_attempts": run.fix_attempts,
        "tokens_total": run.tokens_total, "cost_total": run.cost_total, "started_at": run.started_at.isoformat(),
        "finished_at": run.finished_at.isoformat() if run.finished_at else None, "duration_seconds": duration,
        "cancel_requested": run.cancel_requested,
    }


@router.post("/runs")
async def start_run(body: RunStart) -> dict[str, Any]:
    try:
        run = await orchestrator(body.project).start(body.issue_number)
    except StartError as e:
        raise HTTPException(409, str(e)) from e
    except GitHubError as e:
        raise _gh_error(e) from e
    return _run_summary(run)


@router.get("/runs")
def list_runs(limit: int = Query(50, le=200), project: str | None = None) -> dict[str, Any]:
    with session() as db:
        q = db.query(Run)
        if project:
            q = q.filter(Run.project == get_project(project).id)
        runs = q.order_by(Run.id.desc()).limit(limit).all()
        return {"runs": [_run_summary(r) for r in runs]}


# A run ends when its pull request opens; what the human did with it lives on GitHub.
# Cached briefly so the History page's polling does not hit the GitHub API on every refresh.
_PR_STATE_TTL = 15.0
# Keyed by "<project>:<number>": pull request numbers repeat across repositories.
_pr_state_cache: dict[str, tuple[float, str]] = {}


def _pr_state(pull: dict[str, Any]) -> str:
    if pull.get("merged_at") or pull.get("merged"):
        return "merged"
    return "closed" if pull.get("state") == "closed" else "open"


@router.get("/runs/pull-requests")
async def run_pull_requests() -> dict[str, Any]:
    """Live state (open, merged, closed) of the pull requests that live runs opened, keyed "<project>:<number>"."""
    with session() as db:
        pairs = sorted({(r.project or PRIMARY_ID, r.pr_number) for r in db.query(Run).filter(Run.mode == "live", Run.pr_number.isnot(None)).all()})
    known = {p.id: p for p in projects()}
    pairs = [(pid, n) for pid, n in pairs if pid in known and known[pid].settings.github_configured]
    loop = asyncio.get_running_loop()
    now = loop.time()
    key = lambda pid, n: f"{pid}:{n}"  # noqa: E731
    stale = [(pid, n) for pid, n in pairs if key(pid, n) not in _pr_state_cache or now - _pr_state_cache[key(pid, n)][0] > _PR_STATE_TTL]

    async def fetch(pid: str, n: int) -> None:
        try:
            _pr_state_cache[key(pid, n)] = (now, _pr_state(await github(pid).get_pull(n)))
        except GitHubError:
            pass  # unknown: the UI falls back to the run's own state

    await asyncio.gather(*(fetch(pid, n) for pid, n in stale))
    return {"pull_requests": {key(pid, n): _pr_state_cache[key(pid, n)][1] for pid, n in pairs if key(pid, n) in _pr_state_cache}}


@router.get("/projects")
def list_projects() -> dict[str, Any]:
    """The applications the factory builds, each with its latest run (so both can be watched side by side)."""
    out = []
    with session() as db:
        for p in projects():
            latest = db.query(Run).filter(Run.project == p.id).order_by(Run.id.desc()).first()
            out.append({
                "id": p.id, "name": p.name, "description": p.description, "repo": p.repo, "app_url": p.app_url,
                "app_dir": p.settings.target_app_dir, "latest_run": _run_summary(latest) if latest else None,
            })
    return {"projects": out}


@router.get("/runs/{run_id}")
def get_run(run_id: int) -> dict[str, Any]:
    with session() as db:
        run = db.get(Run, run_id)
        if run is None:
            raise HTTPException(404, "Unknown run")
        executions = db.query(AgentExecution).filter_by(run_id=run_id).order_by(AgentExecution.id).all()
        events = db.query(Event).filter_by(run_id=run_id).order_by(Event.id).all()
        tools = db.query(ToolCall).filter_by(run_id=run_id).order_by(ToolCall.id).all()
        ctx = dict(run.context or {})
        return {
            "run": _run_summary(run),
            "context": {k: v for k, v in ctx.items() if k != "diff"},
            "diff": ctx.get("diff", ""),
            "executions": [
                {
                    "id": e.id, "agent_id": e.agent_id, "attempt": e.attempt, "status": e.status, "activity": e.activity,
                    "provider": e.provider, "model": e.model, "models_called": e.models_called, "simulated": e.simulated,
                    "input": e.input, "output": e.output, "error": e.error, "prompt_tokens": e.prompt_tokens,
                    "completion_tokens": e.completion_tokens, "cost": e.cost, "llm_calls": e.llm_calls,
                    "started_at": e.started_at.isoformat() if e.started_at else None,
                    "finished_at": e.finished_at.isoformat() if e.finished_at else None,
                }
                for e in executions
            ],
            "events": [serialize_event(e) for e in events],
            "tool_calls": [
                {"id": t.id, "agent_id": t.agent_id, "execution_id": t.execution_id, "ts": t.ts.isoformat(), "tool": t.tool, "args": t.args, "ok": t.ok, "result": t.result_summary, "duration_ms": t.duration_ms}
                for t in tools
            ],
        }


@router.post("/runs/{run_id}/cancel")
def cancel_run(run_id: int) -> dict[str, Any]:
    try:
        with session() as db:
            run = db.get(Run, run_id)
            pid = run.project if run else None
        orchestrator(pid).cancel(run_id)
    except KeyError as e:
        raise HTTPException(404, "Unknown run") from e
    return {"ok": True}


@router.get("/overview")
async def overview() -> dict[str, Any]:
    with session() as db:
        runs = db.query(Run).filter(Run.mode == "live").all()
        finished = [r for r in runs if r.finished_at]
        durations = [(r.finished_at - r.started_at).total_seconds() for r in finished]
        recent = db.query(Event).order_by(Event.id.desc()).limit(25).all()
        stats = {
            "active_runs": sum(r.state in ACTIVE for r in runs),
            "prs_created": sum(r.pr_number is not None for r in runs),
            "successful_runs": sum(r.state == "pr_created" for r in runs),
            "failed_runs": sum(r.state in ("failed", "requires_human") for r in runs),
            "cancelled_runs": sum(r.state == "cancelled" for r in runs),
            "avg_duration_seconds": round(sum(durations) / len(durations)) if durations else None,
            "tokens_total": sum(r.tokens_total for r in runs),
            "cost_total": round(sum(r.cost_total for r in runs), 4),
            "runs_by_day": _runs_by_day(runs),
            "by_project": [
                {"id": p.id, "name": p.name, "runs": sum((r.project or PRIMARY_ID) == p.id for r in runs),
                 "prs_created": sum((r.project or PRIMARY_ID) == p.id and r.pr_number is not None for r in runs)}
                for p in projects()
            ],
        }
        run_project = {r.id: r.project or PRIMARY_ID for r in db.query(Run.id, Run.project).filter(Run.id.in_({e.run_id for e in recent if e.run_id}))}
        names = {p.id: p.name for p in projects()}
        activity = []
        for e in recent:
            item = serialize_event(e)
            if len(names) > 1 and e.run_id in run_project:
                item["app"] = names.get(run_project[e.run_id], run_project[e.run_id])
            activity.append(item)
    board_metrics, board_error = await _board_overview()
    return {"factory": stats, "board": board_metrics, "board_error": board_error, "activity": activity, "mode": get_settings().taskforge_mode}


async def _board_overview() -> tuple[dict[str, Any] | None, str | None]:
    """Task metrics across every application's issues, with a per-application breakdown."""
    every: list[dict[str, Any]] = []
    per_project: list[dict[str, Any]] = []
    errors: list[str] = []
    for p in projects():
        if not p.settings.github_configured:
            errors.append(f"{p.name}: GitHub is not configured")
            continue
        try:
            tasks = await board.list_tasks(github(p.id))
        except GitHubError as e:
            errors.append(f"{p.name}: {e}")
            continue
        every += tasks
        m = board.metrics(tasks)
        per_project.append({"id": p.id, "name": p.name, "total": m["total"], "completed": m["by_status"]["completed"], "factory_eligible": m["factory_eligible"]})
    if not per_project:
        return None, "; ".join(errors) or "GitHub is not configured"
    return {**board.metrics(every), "by_project": per_project}, ("; ".join(errors) or None)


def _runs_by_day(runs: list[Run]) -> list[dict[str, Any]]:
    days: dict[str, dict[str, Any]] = {}
    for r in runs:
        d = r.started_at.date().isoformat()
        day = days.setdefault(d, {"day": d, "pr_created": 0, "stopped": 0})
        if r.state == "pr_created":
            day["pr_created"] += 1
        elif r.state in ("failed", "requires_human", "cancelled"):
            day["stopped"] += 1
    return sorted(days.values(), key=lambda x: x["day"])[-14:]


# Server-Sent Events
@router.get("/stream")
async def stream(request: Request, run_id: int | None = None) -> StreamingResponse:
    queue = bus.subscribe()

    async def gen():
        try:
            yield "retry: 3000\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                except TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                if run_id is not None and event.get("run_id") != run_id:
                    continue
                yield f"id: {event['id']}\nevent: factory\ndata: {json.dumps(event)}\n\n"
        finally:
            bus.unsubscribe(queue)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

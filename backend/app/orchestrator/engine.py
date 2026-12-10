"""The orchestrator. It owns the workflow state; agents only receive inputs and return structured outputs.

Live flow for one issue:
  preparing    fetch issue, check eligibility, label it, create an isolated worktree + branch
  analysing    Product Analyst -> RequirementSummary (stops for a human if not ready)
  planning     Solution Architect -> ImplementationPlan
  implementing Developer -> DeveloperResult (real edits in the worktree, restricted tools)
  verifying    QA (runs tests, maps criteria) and Security (scan + review) IN PARALLEL
  fixing       gate failed -> findings go back to the Developer (bounded by max_fix_attempts)
  releasing    Release Manager -> PR text; the orchestrator commits, pushes and opens the PR
  pr_created   issue stays open until a human merges
"""

from __future__ import annotations

import asyncio
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.agents import definitions as agents
from app.agents.registry import get_agent
from app.agents.runtime import AgentFailed, AgentRuntime, RunCancelled
from app.config import Settings, get_settings
from app.integrations.git import GitError, GitRepo
from app.integrations.github import GitHubClient, GitHubError
from app.models.db import AgentExecution, Run, ToolCall, session
from app.orchestrator.states import check_transition
from app.security.scan import scan_change
from app.security.workspace import CommandResult, Workspace
from app.services import labels
from app.services.events import bus
from app.services.llm import BudgetExceeded, LLMError, model_available, provider_status

ACCEPTANCE_RE = re.compile(r"Acceptance tests?:\s*`?(acceptance/[A-Za-z0-9_.-]+\.test\.tsx?)`?", re.IGNORECASE)


class NeedsHuman(RuntimeError):
    pass


class StartError(RuntimeError):
    pass


def now() -> datetime:
    return datetime.now(UTC)


class Orchestrator:
    def __init__(self, settings: Settings | None = None, github: GitHubClient | None = None, project_id: str = "workboard"):
        # One orchestrator per project (app.projects): its settings point at that project's repository.
        self.settings = settings or get_settings()
        self.github = github or GitHubClient(self.settings)
        self.project_id = project_id
        self.tasks: dict[int, asyncio.Task] = {}

    # Public API
    async def start(self, issue_number: int) -> Run:
        if any(not t.done() for t in self.tasks.values()):
            raise StartError("A factory run is already in progress for this application. Wait for it to finish or cancel it.")
        if self.settings.taskforge_mode == "simulation":
            if self.project_id != "workboard":
                raise StartError("Simulation mode replays the WorkBoard demo only")
            from app.orchestrator.simulation import run_simulation

            run = self._create_run(issue_number, "Add priority filtering to the WorkBoard task list", "simulation")
            self.tasks[run.id] = asyncio.create_task(run_simulation(run.id))
            return run
        await self._preflight()
        issue = await self.github.get_issue(issue_number)
        if "pull_request" in issue:
            raise StartError(f"#{issue_number} is a pull request, not an issue")
        if issue["state"] != "open":
            raise StartError(f"Issue #{issue_number} is closed")
        if "factory:ready" not in labels.label_names(issue):
            raise StartError(f"Issue #{issue_number} is not eligible: a maintainer must add the factory:ready label")
        run = self._create_run(issue_number, issue["title"], "live")
        self.tasks[run.id] = asyncio.create_task(self._guarded(run.id, issue))
        return run

    def cancel(self, run_id: int) -> None:
        with session() as db:
            run = db.get(Run, run_id)
            if run is None:
                raise KeyError(run_id)
            run.cancel_requested = True
            db.commit()
        bus.publish("run.cancel_requested", "Cancellation requested", run_id=run_id)
        task = self.tasks.get(run_id)
        if task and not task.done():
            asyncio.get_running_loop().call_later(15, lambda: task.cancel() if not task.done() else None)

    # Preflight
    async def _preflight(self) -> None:
        if not self.settings.github_configured:
            raise StartError("GitHub is not configured (GITHUB_REPO and GitHub App or token)")
        repo = GitRepo(self.settings.target_repo_path)
        if not repo.is_repo():
            raise StartError(f"TARGET_REPO_PATH is not a git repository: {self.settings.target_repo_path}")
        if not (self.settings.target_repo_path / self.settings.target_app_dir / "node_modules").is_dir():
            raise StartError(f"Run `npm ci` in {self.settings.target_app_dir}/ first (agents cannot install packages)")
        status = await provider_status()
        problems = []
        from app.agents.registry import all_agents

        for cfg in all_agents():
            if not cfg.enabled:
                problems.append(f"{cfg.name} is disabled")
                continue
            ok, why = model_available(status, cfg.provider, cfg.model)
            if not ok:
                problems.append(f"{cfg.name} ({cfg.provider}/{cfg.model}): {why}")
        if problems:
            raise StartError("Agents unavailable: " + "; ".join(problems))

    # Run bookkeeping
    def _create_run(self, issue_number: int, title: str, mode: str) -> Run:
        with session() as db:
            run = Run(project=self.project_id, issue_number=issue_number, issue_title=title, mode=mode, state="queued", context={})
            db.add(run)
            db.commit()
        bus.publish("run.created", f"Run #{run.id} queued for issue #{issue_number}", run_id=run.id, simulated=mode == "simulation", data={"issue": issue_number, "project": self.project_id})
        return run

    def _set_state(self, run_id: int, state: str, **fields: Any) -> None:
        with session() as db:
            run = db.get(Run, run_id)
            check_transition(run.state, state)
            run.state = state
            for k, v in fields.items():
                setattr(run, k, v)
            if state in ("pr_created", "failed", "requires_human", "cancelled"):
                run.finished_at = now()
            db.commit()
        bus.publish("run.state", state, run_id=run_id, data={"state": state})

    def _ctx(self, run_id: int, **values: Any) -> None:
        with session() as db:
            run = db.get(Run, run_id)
            run.context = {**(run.context or {}), **values}
            db.commit()

    def _execution(self, run_id: int, agent_id: str, attempt: int, input_summary: dict[str, Any]) -> AgentRuntime:
        cfg = get_agent(agent_id)
        with session() as db:
            ex = AgentExecution(
                run_id=run_id, agent_id=agent_id, attempt=attempt, status="running", provider=cfg.provider, model=cfg.model,
                input=input_summary, started_at=now(), activity="Starting",
            )
            db.add(ex)
            db.commit()
        bus.publish("agent.started", f"{cfg.name} started" + (f" (attempt {attempt})" if attempt > 1 else ""), run_id=run_id, agent_id=agent_id, data={"model": cfg.model, "provider": cfg.provider, "attempt": attempt})
        return AgentRuntime(run_id, ex.id, agent_id, cfg.provider, cfg.model, cfg.temperature)

    def _finish_execution(self, rt: AgentRuntime, status: str, output: dict[str, Any] | None = None, error: str | None = None, message: str = "") -> None:
        with session() as db:
            ex = db.get(AgentExecution, rt.execution_id)
            ex.status, ex.output, ex.error, ex.finished_at = status, output, error, now()
            ex.activity = message or ("Completed" if status == "completed" else (error or status))[:500]
            db.commit()
        name = get_agent(rt.agent_id).name
        event = {"completed": "agent.completed", "failed": "agent.failed", "requires_human": "agent.requires_human"}.get(status, "agent.updated")
        bus.publish(event, message or f"{name} {status.replace('_', ' ')}", run_id=rt.run_id, agent_id=rt.agent_id, data={"status": status, "error": error})

    async def _agent(self, rt: AgentRuntime, coro, ok_message):
        try:
            out = await coro
        except (RunCancelled, asyncio.CancelledError):
            self._finish_execution(rt, "failed", error="Cancelled")
            raise
        except (AgentFailed, LLMError, BudgetExceeded) as e:
            self._finish_execution(rt, "failed", error=str(e))
            raise NeedsHuman(f"{get_agent(rt.agent_id).name}: {e}") from e
        message = ok_message(out) if callable(ok_message) else ok_message
        self._finish_execution(rt, "completed", output=out.model_dump(), message=message)
        return out

    def _record_command(self, rt: AgentRuntime, result: CommandResult) -> None:
        with session() as db:
            db.add(ToolCall(run_id=rt.run_id, execution_id=rt.execution_id, agent_id=rt.agent_id, tool="run_command", args={"command": result.command}, ok=result.passed, result_summary=result.output[-2000:], duration_ms=result.duration_ms))
            db.commit()
        verdict = "passed" if result.passed else "FAILED"
        bus.publish("check.result", f"{result.command} {verdict}", run_id=rt.run_id, agent_id=rt.agent_id, data={"command": result.command, "passed": result.passed, "duration_ms": result.duration_ms})

    # Main flow
    async def _guarded(self, run_id: int, issue: dict[str, Any]) -> None:
        ws: Workspace | None = None
        worktree: Path | None = None
        try:
            ws, worktree = await asyncio.wait_for(self._flow(run_id, issue), timeout=self.settings.run_timeout_seconds)
        except (RunCancelled, asyncio.CancelledError):
            self._end(run_id, "cancelled", "Run cancelled")
            await self._safe_labels(issue["number"], failed=True)
        except TimeoutError:
            self._end(run_id, "requires_human", f"Run timed out after {self.settings.run_timeout_seconds}s")
            await self._escalate(run_id, issue["number"], "The run timed out.")
        except NeedsHuman as e:
            self._end(run_id, "requires_human", str(e))
            await self._escalate(run_id, issue["number"], str(e))
        except (GitError, GitHubError, StartError) as e:
            self._end(run_id, "failed", str(e))
            await self._escalate(run_id, issue["number"], str(e))
        except Exception as e:  # unexpected: keep the message, never leave the run hanging
            self._end(run_id, "failed", f"{type(e).__name__}: {e}")
            await self._escalate(run_id, issue["number"], f"Unexpected error: {type(e).__name__}")
        finally:
            with session() as db:
                wt = db.get(Run, run_id).worktree_path
            if wt:
                GitRepo(self.settings.target_repo_path).remove_worktree(Path(wt))

    def _end(self, run_id: int, state: str, error: str) -> None:
        with session() as db:
            run = db.get(Run, run_id)
            if run.state in ("pr_created", "failed", "requires_human", "cancelled"):
                return
            run.state, run.error, run.finished_at = state, error, now()
            for ex in run.executions:
                if ex.status == "running":
                    ex.status = "requires_human" if state == "requires_human" else "failed"
                    ex.error = ex.error or error
                    ex.finished_at = now()
            db.commit()
        bus.publish("run.state", state, run_id=run_id, data={"state": state, "error": error})
        bus.publish("run.ended", f"Run ended: {state.replace('_', ' ')}. {error}", run_id=run_id, data={"state": state})

    async def _escalate(self, run_id: int, number: int, reason: str) -> None:
        await self._safe_labels(number, failed=True)
        try:
            await self.github.comment(number, f"**TaskForge run #{run_id} stopped and needs a human.**\n\n{reason}\n\nNo pull request was created.")
        except Exception:
            pass

    async def _safe_labels(self, number: int, failed: bool) -> None:
        try:
            if failed:
                await labels.on_factory_failed(self.github, number)
        except Exception:
            pass

    async def _flow(self, run_id: int, issue: dict[str, Any]) -> tuple[Workspace, Path]:
        s = self.settings
        number = issue["number"]

        # Preparing
        self._set_state(run_id, "preparing")
        bus.publish("github.issue", f"Fetched issue #{number}: {issue['title']}", run_id=run_id, data={"url": issue.get("html_url")})
        await labels.on_factory_started(self.github, number)
        bus.publish("github.labels", "Labels: factory:in-progress, status:in-progress", run_id=run_id)
        await self.github.comment(number, f"TaskForge run #{run_id} started. Agents are working on a feature branch; a pull request will follow if verification passes.")

        repo = GitRepo(s.target_repo_path)
        token = await self.github.git_token()
        remote = s.git_remote_url or f"https://github.com/{s.github_repo}.git"
        await asyncio.to_thread(repo.fetch, token if not s.git_remote_url else None, remote, s.github_base_branch)
        base = repo.base_ref(s.github_base_branch)
        branch = f"factory/issue-{number}-run-{run_id}"
        worktree = s.worktrees_dir / f"run-{run_id}"
        await asyncio.to_thread(repo.add_worktree, worktree, branch, base)
        app_root = worktree / s.target_app_dir
        shared_modules = s.target_repo_path / s.target_app_dir / "node_modules"
        if not (app_root / "node_modules").exists():
            os.symlink(shared_modules, app_root / "node_modules")
        ws = Workspace(worktree, s.target_app_dir, base, timeout=s.command_timeout_seconds)
        self._ctx(run_id, base_ref=base, branch=branch, issue={"number": number, "title": issue["title"], "url": issue.get("html_url"), "labels": labels.label_names(issue)})
        with session() as db:
            run = db.get(Run, run_id)
            run.branch, run.worktree_path = branch, str(worktree)
            db.commit()
        bus.publish("git.branch", f"Feature branch {branch} created in an isolated worktree", run_id=run_id, data={"branch": branch, "base": base})

        acceptance_match = ACCEPTANCE_RE.search(issue.get("body") or "")
        acceptance_file = acceptance_match.group(1) if acceptance_match else None
        if acceptance_file and not (app_root / acceptance_file).is_file():
            acceptance_file = None
        ws.own_acceptance = acceptance_file
        self._ctx(run_id, acceptance_file=acceptance_file)

        # Analysing
        self._set_state(run_id, "analysing")
        rt = self._execution(run_id, "analyst", 1, {"issue": number, "title": issue["title"]})
        req = await self._agent(rt, agents.run_analyst(rt, issue), lambda r: f"Requirement ready: {len(r.acceptance_criteria)} criteria")
        self._ctx(run_id, requirement=req.model_dump())
        if not req.ready_for_automation:
            with session() as db:
                ex = db.get(AgentExecution, rt.execution_id)
                ex.status = "requires_human"
                db.commit()
            raise NeedsHuman(f"Product Analyst: not ready for automation. {req.readiness_reason} Ambiguities: {'; '.join(req.ambiguities) or 'none listed'}")
        bus.publish("handoff", "Requirement handed to the Solution Architect", run_id=run_id, agent_id="analyst", data={"to": "architect"})

        # Planning
        self._set_state(run_id, "planning")
        rt = self._execution(run_id, "architect", 1, {"requirement": req.summary})
        plan = await self._agent(rt, agents.run_architect(rt, ws, req, s.architect_max_steps), lambda p: f"Plan: {len(p.files_to_change)} files, {len(p.steps)} steps")
        self._ctx(run_id, plan=plan.model_dump())
        bus.publish("handoff", "Plan handed to the Developer", run_id=run_id, agent_id="architect", data={"to": "developer"})

        # Implementing / verifying / fixing (bounded)
        feedback: dict[str, Any] | None = None
        max_attempts = s.max_fix_attempts + 1
        verification: dict[str, Any] = {}
        for attempt in range(1, max_attempts + 1):
            self._set_state(run_id, "implementing", fix_attempts=attempt - 1)
            rt = self._execution(run_id, "developer", attempt, {"plan": plan.approach, "feedback": bool(feedback)})
            dev = await self._agent(
                rt,
                agents.run_developer(rt, ws, req, plan, acceptance_file, feedback, s.developer_max_steps),
                lambda d: f"Implementation done: {len(d.files_changed)} files",
            )
            changed = await asyncio.to_thread(ws.changed_files)
            diff = await asyncio.to_thread(ws.git_diff)
            self._ctx(run_id, developer=dev.model_dump(), changed_files=changed, diff=diff[:200_000])
            bus.publish("git.changes", f"{len(changed)} files changed in the worktree", run_id=run_id, agent_id="developer", data={"files": changed})
            if not changed:
                raise NeedsHuman("Developer finished without changing any files")

            self._set_state(run_id, "verifying")
            bus.publish("handoff", "Change handed to QA and Security (parallel)", run_id=run_id, agent_id="developer", data={"to": ["qa", "security"]})
            (qa_results, qa_report), (scan, review) = await asyncio.gather(
                self._qa_phase(run_id, attempt, ws, req, acceptance_file, diff),
                self._security_phase(run_id, attempt, req, diff, changed),
            )
            checks_passed = all(r["passed"] for r in qa_results.values())
            blocking = [f for f in scan if f["blocking"]]
            verification = {
                "attempt": attempt,
                "checks": qa_results,
                "checks_passed": checks_passed,
                "scan": scan,
                "blocking_findings": blocking,
                "qa": qa_report,
                "security": review,
                "passed": checks_passed and not blocking,
            }
            history = (self._get_ctx(run_id).get("verification_history") or []) + [_short_verification(verification)]
            self._ctx(run_id, verification=verification, verification_history=history)
            if verification["passed"]:
                bus.publish("verification.passed", f"All mandatory checks passed on attempt {attempt}", run_id=run_id, data={"attempt": attempt})
                break
            failed = [name for name, r in qa_results.items() if not r["passed"]]
            bus.publish(
                "verification.failed",
                f"Verification failed on attempt {attempt}: " + ", ".join(failed + [f["rule"] for f in blocking]),
                run_id=run_id,
                data={"attempt": attempt, "failed_checks": failed, "blocking": blocking},
            )
            if attempt == max_attempts:
                raise NeedsHuman(f"Verification still failing after {max_attempts} developer attempts (limit). Failed: {', '.join(failed + [f['rule'] for f in blocking])}")
            self._set_state(run_id, "fixing", fix_attempts=attempt)
            feedback = {
                "failed_checks": {name: qa_results[name]["output"][-4000:] for name in failed},
                "qa_defects": (qa_report or {}).get("defects", []),
                "blocking_findings": blocking,
                "security_findings": [f for f in (review or {}).get("findings", []) if f.get("severity") in ("medium", "high", "critical")],
            }
            bus.publish("feedback", f"Developer received feedback (fix attempt {attempt} of {s.max_fix_attempts})", run_id=run_id, agent_id="qa", data={"to": "developer"})

        # Releasing
        self._set_state(run_id, "releasing")
        await self._release(run_id, number, issue, ws, worktree, branch, remote, token)
        return ws, worktree

    def _get_ctx(self, run_id: int) -> dict[str, Any]:
        with session() as db:
            return dict(db.get(Run, run_id).context or {})

    async def _qa_phase(self, run_id, attempt, ws: Workspace, req, acceptance_file, diff):
        rt = self._execution(run_id, "qa", attempt, {"acceptance_file": acceptance_file})
        rt.activity("Running unit tests, acceptance tests, type check and lint", "agent.activity")
        commands = [("unit_tests", ws.run_tests), ("typecheck", ws.run_typecheck), ("lint", ws.run_linter)]
        if acceptance_file:
            commands.insert(1, ("acceptance_tests", lambda: ws.run_acceptance(acceptance_file)))
        results: dict[str, Any] = {}
        for name, fn in commands:
            rt.check()
            res = await asyncio.to_thread(fn)
            self._record_command(rt, res)
            results[name] = {"command": res.command, "passed": res.passed, "exit_code": res.exit_code, "output": res.output, "duration_ms": res.duration_ms}
        summary = {k: {"passed": v["passed"], "output_tail": v["output"][-2500:]} for k, v in results.items()}
        try:
            report = await self._agent(rt, agents.run_qa(rt, req, summary, diff), lambda r: f"QA recommendation: {r.recommendation.replace('_', ' ')}")
            return results, report.model_dump()
        except NeedsHuman:
            # QA's LLM analysis is advisory; the deterministic results still stand.
            return results, None

    async def _security_phase(self, run_id, attempt, req, diff, changed):
        rt = self._execution(run_id, "security", attempt, {"files": changed})
        rt.activity("Running deterministic scan on the diff", "agent.activity")
        scan = [f.dict() for f in scan_change(diff, changed, self.settings.target_app_dir)]
        with session() as db:
            db.add(ToolCall(run_id=run_id, execution_id=rt.execution_id, agent_id="security", tool="scan_change", args={"files": len(changed)}, ok=not any(f["blocking"] for f in scan), result_summary=f"{len(scan)} findings"))
            db.commit()
        bus.publish("check.result", f"Deterministic scan: {len(scan)} findings, {sum(f['blocking'] for f in scan)} blocking", run_id=run_id, agent_id="security", data={"passed": not any(f["blocking"] for f in scan)})
        try:
            review = await self._agent(rt, agents.run_security(rt, req, diff, scan), lambda r: f"Review: {r.recommendation.replace('_', ' ')}, {len(r.findings)} findings")
            return scan, review.model_dump()
        except NeedsHuman:
            return scan, None

    async def _release(self, run_id, number, issue, ws: Workspace, worktree: Path, branch: str, remote: str, token: str) -> None:
        s = self.settings
        ctx = self._get_ctx(run_id)
        rt = self._execution(run_id, "release", 1, {"branch": branch})
        executions = _execution_rows(run_id)
        evidence = {
            "issue": {"number": number, "title": issue["title"]},
            "requirement": ctx["requirement"]["summary"],
            "acceptance_criteria": ctx["requirement"]["acceptance_criteria"],
            "developer_summary": ctx["developer"]["summary"],
            "files_changed": ctx["changed_files"],
            "checks": {k: v["passed"] for k, v in ctx["verification"]["checks"].items()},
            "qa_recommendation": (ctx["verification"].get("qa") or {}).get("recommendation", "not available"),
            "security_recommendation": (ctx["verification"].get("security") or {}).get("recommendation", "not available"),
            "attempts": ctx["verification"]["attempt"],
        }
        notes = await self._agent(rt, agents.run_release(rt, evidence), "Pull request text ready")
        sha = await asyncio.to_thread(GitRepo.commit_all, worktree, f"{notes.pr_title}\n\nRefs #{number}. Generated by TaskForge run #{run_id}.", s.target_app_dir)
        bus.publish("git.commit", f"Committed {sha[:8]} on {branch}", run_id=run_id, agent_id="release", data={"sha": sha})
        await asyncio.to_thread(GitRepo.push, worktree, branch, remote, token if not s.git_remote_url else None)
        bus.publish("git.push", f"Pushed {branch}", run_id=run_id, agent_id="release")
        body = build_pr_body(notes.model_dump(), number, ctx, executions, run_id)
        pr = await self.github.create_pull(notes.pr_title[:120], body, branch, s.github_base_branch)
        bus.publish("github.pr", f"Pull request #{pr['number']} created", run_id=run_id, agent_id="release", data={"url": pr["html_url"], "number": pr["number"]})
        await labels.on_pr_created(self.github, number)
        await self.github.comment(number, build_issue_summary(run_id, pr, ctx, executions))
        self._ctx(run_id, release=notes.model_dump(), pr={"number": pr["number"], "url": pr["html_url"], "sha": sha})
        self._set_state(run_id, "pr_created", pr_number=pr["number"], pr_url=pr["html_url"])
        bus.publish("run.ended", f"Pull request #{pr['number']} is waiting for human review. The factory cannot approve or merge it.", run_id=run_id, data={"state": "pr_created"})


def _short_verification(v: dict[str, Any]) -> dict[str, Any]:
    return {"attempt": v["attempt"], "checks": {k: r["passed"] for k, r in v["checks"].items()}, "blocking": len(v["blocking_findings"]), "passed": v["passed"]}


def _execution_rows(run_id: int) -> list[dict[str, Any]]:
    from app.agents.registry import get_agent as cfg

    with session() as db:
        rows = db.query(AgentExecution).filter_by(run_id=run_id).order_by(AgentExecution.id).all()
        out = []
        for ex in rows:
            secs = (ex.finished_at - ex.started_at).total_seconds() if ex.finished_at and ex.started_at else 0
            out.append({"agent": cfg(ex.agent_id).name, "attempt": ex.attempt, "configured": f"{ex.provider}/{ex.model}", "called": ", ".join(ex.models_called or []) or "none", "tokens": ex.prompt_tokens + ex.completion_tokens, "seconds": round(secs), "status": ex.status})
        return out


def build_pr_body(notes: dict[str, Any], number: int, ctx: dict[str, Any], executions: list[dict[str, Any]], run_id: int) -> str:
    v = ctx["verification"]
    checks = "\n".join(f"| {name.replace('_', ' ')} | `{r['command']}` | {'✅ passed' if r['passed'] else '❌ failed'} |" for name, r in v["checks"].items())
    scan = v["scan"]
    scan_line = "No findings." if not scan else "\n".join(f"- **{f['severity']}** {f['rule']} in `{f['file']}`" for f in scan)
    sec = v.get("security") or {}
    sec_lines = "\n".join(f"- **{f['severity']}** {f['title']}: {f['detail']}" for f in sec.get("findings", [])) or "No findings."
    qa = v.get("qa") or {}
    history = "\n".join(f"- Attempt {h['attempt']}: {'passed' if h['passed'] else 'failed'} ({', '.join(k for k, ok in h['checks'].items() if not ok) or 'all checks green'})" for h in ctx.get("verification_history", []))
    agents_rows = "\n".join(f"| {e['agent']} | {e['attempt']} | `{e['configured']}` | `{e['called']}` | {e['tokens']:,} | {e['seconds']}s |" for e in executions)
    reviewer = "\n".join(f"- [ ] {n}" for n in notes.get("reviewer_notes", []))
    files = "\n".join(f"- `{f}`" for f in ctx["changed_files"])
    return f"""{notes['summary']}

Closes #{number}

### Files changed
{files}

### Independent verification (deterministic)
| Check | Command | Result |
| --- | --- | --- |
{checks}

**Deterministic scan:** {scan_line}

### Verification history (bounded fix loop)
{history}

### Agent reviews (advisory)
**QA:** {qa.get('recommendation', 'not available').replace('_', ' ')}. {qa.get('notes', '')}

**Security reviewer:** {sec.get('recommendation', 'not available').replace('_', ' ')}. {sec.get('summary', '')}
{sec_lines}

### For the human reviewer
{reviewer}

<details><summary>Factory run #{run_id}: agents and models</summary>

| Agent | Attempt | Configured | Model reported by provider | Tokens | Time |
| --- | --- | --- | --- | --- | --- |
{agents_rows}

</details>

> Created by TaskForge. **Human review and approval are required before merge.** The factory cannot approve or merge pull requests.
"""


def build_issue_summary(run_id: int, pr: dict[str, Any], ctx: dict[str, Any], executions: list[dict[str, Any]]) -> str:
    v = ctx["verification"]
    tokens = sum(e["tokens"] for e in executions)
    return (
        f"**TaskForge run #{run_id} opened {pr['html_url']}** for human review.\n\n"
        f"- Verification passed on attempt {v['attempt']} of the bounded loop\n"
        f"- Checks: " + ", ".join(f"{k.replace('_', ' ')} {'passed' if r['passed'] else 'failed'}" for k, r in v["checks"].items()) + "\n"
        f"- {len(executions)} agent executions, {tokens:,} tokens\n\n"
        "This issue closes when a human merges the pull request."
    )

"""Simulation mode: a deterministic, clearly labelled replay of a factory run.

No model is called, no file is changed and nothing is written to GitHub. Every event and agent
execution is stored with simulated=True and the UI marks it as SIMULATION. Use it only as a
fallback when Ollama or the network is unavailable, and say so on stage.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from app.agents.registry import get_agent
from app.models.db import AgentExecution, Run, session
from app.services.events import bus

STEP = 1.4

SCRIPT: list[tuple[str, str | None, str, dict]] = [
    ("state", None, "preparing", {}),
    ("event", None, "Fetched issue #4: Add priority filtering to the WorkBoard task list", {}),
    ("event", None, "Feature branch factory/issue-4-sim created in an isolated worktree", {}),
    ("state", None, "analysing", {}),
    ("agent", "analyst", "Requirement ready: 7 criteria", {"summary": "Add a multi-select priority filter that combines with search and shows an empty state."}),
    ("state", None, "planning", {}),
    ("agent", "architect", "Plan: 3 files, 5 steps", {"approach": "Add a PriorityFilter component, extend filterTasks with priorities, render an empty state in App."}),
    ("state", None, "implementing", {}),
    ("agent", "developer", "Implementation done: 4 files", {"summary": "PriorityFilter component, filterTasks priorities, empty state, unit tests."}),
    ("state", None, "verifying", {}),
    ("parallel", None, "QA and Security started in parallel", {}),
    ("event", "qa", "acceptance tests FAILED: empty state text missing", {}),
    ("event", None, "Verification failed on attempt 1: acceptance_tests", {}),
    ("state", None, "fixing", {}),
    ("event", "qa", "Developer received feedback (fix attempt 1 of 2)", {}),
    ("state", None, "implementing", {}),
    ("agent2", "developer", "Fix applied: empty state now shows 'No tasks match your filters'", {}),
    ("state", None, "verifying", {}),
    ("parallel2", None, "All mandatory checks passed on attempt 2", {}),
    ("state", None, "releasing", {}),
    ("agent", "release", "Pull request text ready", {"pr_title": "Add priority filtering to the WorkBoard task list"}),
    ("event", "release", "SIMULATION: no pull request was created", {}),
    ("end", None, "", {}),
]


def _sim_execution(run_id: int, agent_id: str, attempt: int, message: str, output: dict) -> int:
    cfg = get_agent(agent_id)
    start = datetime.now(UTC)
    with session() as db:
        ex = AgentExecution(run_id=run_id, agent_id=agent_id, attempt=attempt, status="running", provider=cfg.provider, model=cfg.model, simulated=True, started_at=start, activity="SIMULATION")
        db.add(ex)
        db.commit()
        ex_id = ex.id
    bus.publish("agent.started", f"{cfg.name} started (simulated)", run_id=run_id, agent_id=agent_id, simulated=True)
    return ex_id


def _complete(ex_id: int, run_id: int, agent_id: str, message: str, output: dict, status: str = "completed") -> None:
    with session() as db:
        ex = db.get(AgentExecution, ex_id)
        ex.status, ex.output, ex.activity, ex.finished_at = status, {"simulated": True, **output}, message, datetime.now(UTC)
        db.commit()
    bus.publish("agent.completed", f"{message} (simulated)", run_id=run_id, agent_id=agent_id, simulated=True)


def _state(run_id: int, state: str) -> None:
    with session() as db:
        run = db.get(Run, run_id)
        run.state = state
        if state in ("pr_created", "requires_human", "failed", "cancelled"):
            run.finished_at = datetime.now(UTC)
        db.commit()
    bus.publish("run.state", state, run_id=run_id, data={"state": state}, simulated=True)


async def run_simulation(run_id: int) -> None:
    try:
        for kind, agent, text, out in SCRIPT:
            with session() as db:
                if db.get(Run, run_id).cancel_requested:
                    _state(run_id, "cancelled")
                    return
            await asyncio.sleep(STEP)
            if kind == "state":
                _state(run_id, text)
            elif kind == "event":
                bus.publish("sim.event", text, run_id=run_id, agent_id=agent, simulated=True)
            elif kind in ("agent", "agent2"):
                attempt = 2 if kind == "agent2" else 1
                ex = _sim_execution(run_id, agent, attempt, text, out)
                await asyncio.sleep(STEP)
                _complete(ex, run_id, agent, text, out)
            elif kind in ("parallel", "parallel2"):
                attempt = 2 if kind == "parallel2" else 1
                qa = _sim_execution(run_id, "qa", attempt, "", {})
                sec = _sim_execution(run_id, "security", attempt, "", {})
                await asyncio.sleep(STEP * 1.5)
                ok = kind == "parallel2"
                _complete(qa, run_id, "qa", "QA recommendation: ready" if ok else "QA recommendation: fix required", {"recommendation": "ready" if ok else "fix_required"})
                _complete(sec, run_id, "security", "Review: approve, 0 findings", {"recommendation": "approve"})
                bus.publish("sim.event", text, run_id=run_id, simulated=True)
            elif kind == "end":
                with session() as db:
                    run = db.get(Run, run_id)
                    run.state, run.error, run.finished_at = "requires_human", "Simulation finished. No pull request was created.", datetime.now(UTC)
                    db.commit()
                bus.publish("run.ended", "Simulation finished. Nothing was changed on GitHub.", run_id=run_id, simulated=True, data={"state": "requires_human"})
    except asyncio.CancelledError:
        _state(run_id, "cancelled")

import asyncio

import pytest
from fastapi.testclient import TestClient

from app.api import routes
from app.models.db import Event, Run, session
from app.orchestrator.engine import Orchestrator
from tests.conftest import FakeGitHub, priority_issue


@pytest.fixture
def client(settings, monkeypatch):
    from app.main import app

    gh = FakeGitHub({7: priority_issue(7)})
    monkeypatch.setattr(routes, "_orchestrator", Orchestrator(settings, github=gh))
    monkeypatch.setattr("app.main.init_db", lambda: None)
    with TestClient(app) as c:
        yield c


def test_agents_are_registered_with_distinct_models(client):
    agents = client.get("/api/agents").json()["agents"]
    assert [a["id"] for a in agents] == ["analyst", "architect", "developer", "qa", "security", "release"]
    assert len({a["model"] for a in agents}) == 6
    assert all(a["instructions"] for a in agents)
    # Ollama is not running in the test environment: agents are reported unavailable, not faked
    assert not any(a["available"] for a in agents)


def test_agent_model_can_be_changed(client):
    r = client.put("/api/agents/qa", json={"provider": "openai", "model": "gpt-4.1-mini"})
    assert r.status_code == 200 and r.json()["provider"] == "openai"
    assert client.put("/api/agents/qa", json={"provider": "nope"}).status_code == 422


def test_readiness_reports_what_is_missing(client):
    data = client.get("/api/readiness").json()
    assert data["mode"] == "live" and data["ready"] is False
    assert data["workspace"]["is_git_repo"] and data["workspace"]["dependencies_installed"]
    assert data["providers"]["ollama"]["available"] is False


def test_start_refuses_when_agents_are_unavailable(client):
    r = client.post("/api/runs", json={"issue_number": 7})
    assert r.status_code == 409 and "unavailable" in r.json()["detail"]


def test_simulation_mode_is_labelled_and_writes_nothing(client, settings, monkeypatch):
    import app.orchestrator.simulation as sim

    monkeypatch.setattr(sim, "STEP", 0.01)
    settings.taskforge_mode = "simulation"
    run = client.post("/api/runs", json={"issue_number": 7}).json()
    assert run["mode"] == "simulation"
    for _ in range(300):
        state = client.get(f"/api/runs/{run['id']}").json()
        if state["run"]["finished_at"]:
            break
        asyncio.run(asyncio.sleep(0.02))
    detail = client.get(f"/api/runs/{run['id']}").json()
    assert detail["events"] and all(e["simulated"] for e in detail["events"])
    assert all(e["simulated"] and not e["models_called"] for e in detail["executions"])
    assert detail["run"]["pr_number"] is None
    gh = routes._orchestrator.github
    assert gh.pulls == [] and gh.comments == []


def test_board_requires_github_configuration(client, settings):
    settings.github_token = ""
    r = client.get("/api/board")
    assert r.status_code == 409 and "not configured" in r.json()["detail"]


def test_timestamps_are_sent_in_utc(client):
    # SQLite drops the time zone; without an explicit offset browsers read the time as local (timers off by hours)
    from datetime import datetime

    with session() as db:
        run = Run(issue_number=7, issue_title="t", mode="live", state="planning", context={})
        db.add(run)
        db.commit()
        run_id = run.id
    started = client.get(f"/api/runs/{run_id}").json()["run"]["started_at"]
    assert started.endswith("+00:00")
    assert abs((datetime.fromisoformat(started) - datetime.now(datetime.fromisoformat(started).tzinfo)).total_seconds()) < 60


def test_run_pull_requests_report_what_the_human_did(client, monkeypatch):
    # The run stops at "PR awaiting human review"; the page must not keep saying so after a merge or close
    monkeypatch.setattr(routes, "_pr_state_cache", {})
    gh = routes._orchestrator.github
    gh.pulls = [
        {"number": 100, "state": "open", "merged_at": None},
        {"number": 101, "state": "closed", "merged_at": "2026-12-09T10:00:00Z"},
        {"number": 102, "state": "closed", "merged_at": None},
    ]
    with session() as db:
        for n in (100, 101, 102, 999):  # 999: GitHub does not know it
            db.add(Run(issue_number=7, issue_title="t", mode="live", state="pr_created", pr_number=n, context={}))
        db.add(Run(issue_number=7, issue_title="t", mode="simulation", state="pr_created", pr_number=500, context={}))
        db.commit()

    async def get_pull(n):
        if n == 999:
            from app.integrations.github import GitHubError

            raise GitHubError("Not Found", 404)
        return next(p for p in gh.pulls if p["number"] == n)

    monkeypatch.setattr(gh, "get_pull", get_pull)
    r = client.get("/api/runs/pull-requests")
    assert r.status_code == 200
    assert r.json()["pull_requests"] == {"workboard:100": "open", "workboard:101": "merged", "workboard:102": "closed"}

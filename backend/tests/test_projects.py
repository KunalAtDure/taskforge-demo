"""Several applications, each in its own repository: one run at a time per project, projects side by side."""

import asyncio
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

from app.api import routes
from app.models import db as dbmod
from app.models.db import Event, Run, session
from app.orchestrator.engine import Orchestrator
from app.projects import load_projects
from tests.conftest import FakeGitHub, priority_issue


def write_projects(tmp_path, other_path):
    cfg = tmp_path / "projects.yaml"
    cfg.write_text(
        "projects:\n"
        "  - id: workboard\n    name: WorkBoard\n"
        f"  - id: onboarding\n    name: Onboarding wizard\n    repo: acme/onboarding\n    path: {other_path}\n"
        "    app_dir: app\n    app_url: https://acme.github.io/onboarding/\n"
    )
    return cfg


def test_projects_default_to_the_single_configured_repository(settings):
    projects = load_projects(settings)
    assert [p.id for p in projects] == ["workboard"]
    assert projects[0].settings is settings


def test_each_project_gets_its_own_repository_settings(settings, tmp_path):
    other = tmp_path / "onboarding-clone"
    settings.projects_config_path = write_projects(tmp_path, other)
    wb, ob = load_projects(settings)
    assert wb.settings.github_repo == settings.github_repo and wb.settings.target_app_dir == "demo-app"
    assert ob.repo == "acme/onboarding" and ob.settings.target_repo_path == other and ob.settings.target_app_dir == "app"
    # Shared factory settings (limits, models, storage) are the same object values; the primary is untouched
    assert ob.settings.run_token_budget == settings.run_token_budget and ob.settings.data_dir == settings.data_dir
    assert settings.github_repo != "acme/onboarding"


@pytest.fixture
def two_projects(settings, tmp_path, monkeypatch):
    from app.main import app

    settings.projects_config_path = write_projects(tmp_path, tmp_path / "onboarding-clone")
    projects = load_projects(settings)
    monkeypatch.setattr(routes, "_projects", projects)
    monkeypatch.setattr(routes, "_orchestrator", Orchestrator(settings, github=FakeGitHub({7: priority_issue(7)})))
    other = Orchestrator(projects[1].settings, github=FakeGitHub({3: priority_issue(3)}), project_id="onboarding")
    monkeypatch.setattr(routes, "_project_orchestrators", {"onboarding": other})
    monkeypatch.setattr("app.main.init_db", lambda: None)
    with TestClient(app) as c:
        yield c


def test_a_run_in_one_project_does_not_block_another(two_projects):
    loop_future = asyncio.new_event_loop().create_future()  # never done: a run in progress
    routes._orchestrator.tasks[1] = loop_future
    busy = two_projects.post("/api/runs", json={"issue_number": 7})
    assert busy.status_code == 409 and "already in progress" in busy.json()["detail"]
    # The onboarding project is free: it gets as far as its own preflight (agents are not reachable in tests)
    other = two_projects.post("/api/runs", json={"issue_number": 3, "project": "onboarding"})
    assert other.status_code == 409 and "already in progress" not in other.json()["detail"]
    assert two_projects.post("/api/runs", json={"issue_number": 3, "project": "nope"}).status_code == 404


def test_projects_endpoint_lists_both_with_their_latest_run(two_projects):
    with session() as db:
        db.add(Run(project="onboarding", issue_number=3, issue_title="Wizard", mode="live", state="planning", context={}))
        db.commit()
    data = two_projects.get("/api/projects").json()["projects"]
    assert [p["id"] for p in data] == ["workboard", "onboarding"]
    assert data[0]["latest_run"] is None
    assert data[1]["latest_run"]["issue_title"] == "Wizard" and data[1]["latest_run"]["project"] == "onboarding"
    assert data[1]["repo"] == "acme/onboarding" and data[1]["app_url"].startswith("https://")
    runs = two_projects.get("/api/runs", params={"project": "onboarding"}).json()["runs"]
    assert [r["project"] for r in runs] == ["onboarding"]


def test_issues_and_readiness_are_per_project(two_projects):
    wb = two_projects.get("/api/github/issues").json()
    ob = two_projects.get("/api/github/issues", params={"project": "onboarding"}).json()
    assert wb["eligible"] == [7] and ob["eligible"] == [3]
    ready = two_projects.get("/api/readiness").json()
    assert [p["id"] for p in ready["projects"]] == ["workboard", "onboarding"]
    assert ready["projects"][1]["workspace"]["app_dir"] == "app"
    assert two_projects.post("/api/github/seed", params={"project": "onboarding"}).status_code == 409


def test_pull_request_states_are_keyed_by_project(two_projects, monkeypatch):
    monkeypatch.setattr(routes, "_pr_state_cache", {})
    routes._orchestrator.github.pulls = [{"number": 5, "state": "closed", "merged_at": "2026-12-09T10:00:00Z"}]
    routes._project_orchestrators["onboarding"].github.pulls = [{"number": 5, "state": "open", "merged_at": None}]
    with session() as db:
        db.add(Run(project="workboard", issue_number=7, issue_title="t", mode="live", state="pr_created", pr_number=5, context={}))
        db.add(Run(project="onboarding", issue_number=3, issue_title="t", mode="live", state="pr_created", pr_number=5, context={}))
        db.commit()
    assert two_projects.get("/api/runs/pull-requests").json()["pull_requests"] == {"onboarding:5": "open", "workboard:5": "merged"}


def test_existing_databases_gain_the_project_column(tmp_path):
    url = f"sqlite:///{tmp_path / 'old.db'}"
    with create_engine(url).begin() as conn:
        conn.execute(text("CREATE TABLE runs (id INTEGER PRIMARY KEY, issue_number INTEGER, issue_title VARCHAR(300), mode VARCHAR(20), state VARCHAR(30), context JSON, started_at DATETIME)"))
        conn.execute(text("INSERT INTO runs (id, issue_number, issue_title, mode, state, context) VALUES (1, 7, 't', 'live', 'pr_created', '{}')"))
    engine = create_engine(url)
    dbmod._add_missing_columns(engine)
    assert "project" in {c["name"] for c in inspect(engine).get_columns("runs")}
    with engine.connect() as conn:
        assert conn.execute(text("SELECT project FROM runs WHERE id = 1")).scalar() == "workboard"


def test_model_calls_queue_beyond_the_concurrency_limit(settings, monkeypatch):
    import litellm

    from app.services.llm import LiteLLMClient

    settings.llm_max_concurrency = 2
    in_flight = peak = 0

    async def fake_completion(**kwargs):
        nonlocal in_flight, peak
        in_flight += 1
        peak = max(peak, in_flight)
        await asyncio.sleep(0.02)
        in_flight -= 1
        msg = SimpleNamespace(content="{}", tool_calls=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)], usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1), model="m")

    monkeypatch.setattr(litellm, "acompletion", fake_completion)

    async def go():
        client = LiteLLMClient()
        await asyncio.gather(*(client.complete(provider="ollama", model="m", messages=[{"role": "user", "content": "hi"}]) for _ in range(6)))

    asyncio.run(go())
    assert peak == 2


def test_overview_counts_every_applications_tasks_and_labels_activity(two_projects):
    with session() as db:
        run = Run(project="onboarding", issue_number=3, issue_title="t", mode="live", state="pr_created")
        db.add(run)
        db.flush()
        db.add(Event(run_id=run.id, type="run.state", message="pr_created"))
        db.commit()
    data = two_projects.get("/api/overview").json()
    assert data["board"]["total"] == 2
    assert [(p["name"], p["total"]) for p in data["board"]["by_project"]] == [("WorkBoard", 1), ("Onboarding wizard", 1)]
    assert data["board_error"] is None
    assert data["activity"][0]["app"] == "Onboarding wizard"

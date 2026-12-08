import json

import httpx
import pytest
import respx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.agents.runtime import AgentFailed, AgentRuntime
from app.agents.schemas import RequirementSummary
from app.config import Settings
from app.integrations.github import GitHubClient
from app.models.db import AgentExecution, Run, session
from app.services import board, labels
from app.services.llm import extract_json, model_available
from app.services.seed import DEMO_ISSUES


def test_board_status_mapping():
    assert labels.board_status({"state": "closed", "labels": []}) == "completed"
    assert labels.board_status({"state": "open", "labels": [{"name": "status:in-progress"}]}) == "in-progress"
    assert labels.board_status({"state": "open", "labels": [{"name": "status:todo"}]}) == "todo"


def test_issue_body_round_trip():
    body = board.build_body("Do the thing", "Priya", "2026-12-18", ["One", "Two"], "Acceptance tests: `acceptance/x.test.tsx`")
    task = board.to_task({"number": 1, "title": "T", "state": "open", "body": body, "labels": [{"name": "priority:high"}, {"name": "factory:ready"}]})
    assert task["owner"] == "Priya" and task["due_date"] == "2026-12-18" and task["acceptance_criteria"] == ["One", "Two"]
    assert task["description"] == "Do the thing" and task["priority"] == "high" and task["factory"] == "ready"


def test_metrics_count_by_status_and_priority():
    tasks = [board.to_task({"number": i, "title": "t", "state": s, "body": "", "labels": [{"name": f"priority:{p}"}]}) for i, (s, p) in enumerate([("open", "high"), ("closed", "low"), ("open", "low")])]
    m = board.metrics(tasks)
    assert m["by_status"] == {"todo": 2, "in-progress": 0, "completed": 1} and m["open_by_priority"]["low"] == 1


def test_seed_data_shape():
    statuses = [i["status"] for i in DEMO_ISSUES]
    assert statuses.count("completed") >= 3 and statuses.count("in-progress") == 2 and statuses.count("todo") >= 2
    assert sum(1 for i in DEMO_ISSUES if i.get("factory")) == 1


def test_extract_json_tolerates_thinking_and_fences():
    assert extract_json('<think>x</think>\n```json\n{"a": [1]}\n```') == {"a": [1]}
    with pytest.raises(ValueError):
        extract_json("no json here")


def test_model_availability_for_ollama():
    status = {"ollama": {"available": True, "models": ["llama3.1:8b", "qwen2.5:14b"], "detail": ""}}
    assert model_available(status, "ollama", "llama3.1:8b")[0]
    ok, why = model_available(status, "ollama", "gemma3:12b")
    assert not ok and "ollama pull gemma3:12b" in why
    assert not model_available({"openai": {"available": False, "models": [], "detail": "OPENAI_API_KEY not set"}}, "openai", "gpt")[0]


async def test_structured_output_is_repaired_then_validated(settings, scripted):
    with session() as db:
        run = Run(issue_number=1, issue_title="t", mode="live", state="analysing", context={})
        db.add(run)
        db.commit()
        ex = AgentExecution(run_id=run.id, agent_id="analyst", provider="ollama", model="llama3.1:8b")
        db.add(ex)
        db.commit()
    rt = AgentRuntime(run.id, ex.id, "analyst", "ollama", "llama3.1:8b", 0.1)
    good = {"summary": "s", "acceptance_criteria": ["a"], "ready_for_automation": True, "readiness_reason": "ok"}
    scripted.add("analyst", {"content": "Sure! {not json"}, {"content": json.dumps(good)})
    out = await rt.structured("sys", "user", RequirementSummary)
    assert out.summary == "s"
    with session() as db:
        assert db.get(AgentExecution, ex.id).llm_calls == 2 and db.get(Run, run.id).tokens_total == 320
    scripted.add("analyst", {"content": "x"}, {"content": "y"}, {"content": "z"})
    with pytest.raises(AgentFailed):
        await rt.structured("sys", "user", RequirementSummary)


async def test_token_budget_is_enforced(settings, scripted):
    from app.services.llm import BudgetExceeded

    settings.run_token_budget = 100
    with session() as db:
        run = Run(issue_number=1, issue_title="t", mode="live", state="analysing", context={}, tokens_total=150)
        db.add(run)
        db.commit()
        ex = AgentExecution(run_id=run.id, agent_id="analyst", provider="ollama", model="m")
        db.add(ex)
        db.commit()
    rt = AgentRuntime(run.id, ex.id, "analyst", "ollama", "m", 0.1)
    with pytest.raises(BudgetExceeded):
        await rt.structured("s", "u", RequirementSummary)
    assert scripted.calls == []


@respx.mock
async def test_github_app_auth_mints_a_scoped_installation_token(tmp_path):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = tmp_path / "app.pem"
    pem.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    s = Settings(_env_file=None, github_repo="acme/wb", github_app_id="123", github_app_private_key_path=str(pem))
    respx.get("https://api.github.com/repos/acme/wb/installation").mock(return_value=httpx.Response(200, json={"id": 9}))
    mint = respx.post("https://api.github.com/app/installations/9/access_tokens").mock(return_value=httpx.Response(201, json={"token": "ghs_x"}))
    issue = respx.get("https://api.github.com/repos/acme/wb/issues/1").mock(return_value=httpx.Response(200, json={"number": 1}))
    gh = GitHubClient(s)
    assert gh.auth.kind == "github_app"
    await gh.get_issue(1)
    await gh.get_issue(1)
    assert mint.call_count == 1  # cached
    perms = json.loads(mint.calls[0].request.content)["permissions"]
    assert "workflows" not in perms and "administration" not in perms
    assert issue.calls[0].request.headers["Authorization"] == "Bearer ghs_x"


@respx.mock
async def test_label_transitions_follow_the_policy():
    s = Settings(_env_file=None, github_repo="acme/wb", github_token="t")
    gh = GitHubClient(s)
    removed = respx.delete(url__regex=r".*/issues/5/labels/.*").mock(return_value=httpx.Response(200, json=[]))
    added = respx.post("https://api.github.com/repos/acme/wb/issues/5/labels").mock(return_value=httpx.Response(200, json=[]))
    await labels.on_pr_created(gh, 5)
    assert json.loads(added.calls[0].request.content) == {"labels": ["factory:review"]}
    assert removed.calls[0].request.url.path.endswith("factory:in-progress")

import asyncio

from pydantic import BaseModel

from app.agents.runtime import AgentRuntime, Tool
from app.models.db import AgentExecution, Run, session


class Plan(BaseModel):
    summary: str


def _runtime() -> AgentRuntime:
    with session() as db:
        run = Run(issue_number=1, issue_title="t", mode="live", state="planning")
        db.add(run)
        db.flush()
        ex = AgentExecution(run_id=run.id, agent_id="architect", provider="ollama", model="m")
        db.add(ex)
        db.commit()
        return AgentRuntime(run.id, ex.id, "architect", "ollama", "m", 0.1)


def test_an_agent_that_keeps_exploring_is_made_to_finish_on_its_last_step(settings, scripted):
    reads = [{"tools": [("read_file", {"path": f"src/f{i}.ts"})]} for i in range(5)]
    scripted.add("architect", *reads, {"tools": [("finish", {"summary": "best effort plan"})]})
    tools = [Tool("read_file", "Read a file.", {"type": "object", "properties": {"path": {"type": "string"}}}, lambda a: "contents")]

    plan = asyncio.run(_runtime().tool_loop("system", "task", tools, Plan, max_steps=6))

    assert plan.summary == "best effort plan"
    calls = [c for c in scripted.calls if c["agent"] == "architect"]
    assert [c["tools"] for c in calls[:5]] == [["read_file", "finish"]] * 5
    assert calls[5]["tools"] == ["finish"]
    prompts = [m["content"] for m in calls[5]["messages"] if m["role"] == "user"]
    assert any("3 steps left" in p for p in prompts)
    assert "last step" in prompts[-1]

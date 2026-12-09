from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class TaskCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = ""
    priority: Literal["low", "medium", "high"] = "medium"
    owner: str = ""
    due_date: str = ""
    acceptance_criteria: list[str] = Field(default_factory=list)
    status: Literal["todo", "in-progress", "completed"] = "todo"


class TaskUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    priority: Literal["low", "medium", "high"] | None = None
    owner: str | None = None
    due_date: str | None = None
    acceptance_criteria: list[str] | None = None
    status: Literal["todo", "in-progress", "completed"] | None = None


class AgentUpdate(BaseModel):
    provider: Literal["ollama", "anthropic", "openai", "gemini"] | None = None
    model: str | None = Field(default=None, min_length=1, max_length=120)
    enabled: bool | None = None
    temperature: float | None = Field(default=None, ge=0, le=1)


class RunStart(BaseModel):
    issue_number: int = Field(gt=0)
    project: str | None = None  # default: the primary project (WorkBoard)

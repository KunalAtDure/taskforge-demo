"""Structured agent outputs. Every handoff between agents is one of these, validated."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class RequirementSummary(BaseModel):
    summary: str = Field(description="One or two sentences: what must change and why")
    acceptance_criteria: list[str] = Field(description="Testable criteria, one per item")
    assumptions: list[str] = Field(default_factory=list)
    ambiguities: list[str] = Field(default_factory=list, description="Missing or unclear information")
    risks: list[str] = Field(default_factory=list)
    ready_for_automation: bool = Field(description="True only if the issue is clear and bounded enough for agents")
    readiness_reason: str


class FileChange(BaseModel):
    path: str = Field(description="Path relative to the target app, e.g. src/App.tsx")
    change: str = Field(description="What changes in this file")


class ImplementationPlan(BaseModel):
    approach: str
    files_to_change: list[FileChange]
    steps: list[str]
    dependencies: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    architecture_notes: str = ""


class DeveloperResult(BaseModel):
    summary: str = Field(description="What was implemented")
    files_changed: list[str] = Field(default_factory=list)
    tests_added: list[str] = Field(default_factory=list)
    notes: str = ""


class TestScenario(BaseModel):
    criterion: str
    covered_by: str = Field(description="Test file and name that covers it, or 'not covered'")
    covered: bool


class Defect(BaseModel):
    title: str
    detail: str
    evidence: str = ""


class QAReport(BaseModel):
    scenarios: list[TestScenario] = Field(default_factory=list)
    edge_cases: list[str] = Field(default_factory=list)
    defects: list[Defect] = Field(default_factory=list)
    recommendation: Literal["ready", "fix_required"]
    notes: str = ""


class Finding(BaseModel):
    severity: Literal["info", "low", "medium", "high", "critical"]
    title: str
    detail: str
    file: str = ""
    suggestion: str = ""


class SecurityReview(BaseModel):
    findings: list[Finding] = Field(default_factory=list)
    follows_conventions: bool = True
    criteria_addressed: bool = True
    recommendation: Literal["approve", "changes_suggested", "block"]
    summary: str = ""


class ReleaseNotes(BaseModel):
    pr_title: str = Field(description="Under 72 characters, imperative mood")
    summary: str = Field(description="Two to four sentences for reviewers")
    reviewer_notes: list[str] = Field(default_factory=list, description="What a human reviewer should check")

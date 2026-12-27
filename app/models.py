"""Data shapes.

The *Draft models double as the JSON schema sent to Claude, so every field is
required and extra keys are forbidden. IDs are absent from them on purpose: code
assigns IDs, because a model can skip or repeat numbers.
"""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Priority = Literal["high", "medium", "low"]
Category = Literal[
    "feature", "bug", "security", "performance", "infrastructure", "tech_debt", "documentation"
]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---- AI step 1: extract ----
class RequirementDraft(Strict):
    source_quote: str = Field(description="Exact, contiguous words copied from the document")
    statement: str = Field(description="The requirement in one plain sentence")
    kind: Literal["functional", "non_functional", "constraint"]


class ExtractionDraft(Strict):
    summary: str = Field(description="Two to four sentences on what is being asked for and why")
    requirements: list[RequirementDraft]
    open_questions: list[str] = Field(description="What the team must answer before building")
    out_of_scope: list[str] = Field(description="Ideas the document rejects or defers")


# ---- AI step 2: plan ----
class Criterion(Strict):
    given: str
    when: str
    then: str


class StoryDraft(Strict):
    title: str
    as_a: str
    i_want: str
    so_that: str
    description: str
    acceptance_criteria: list[Criterion]
    category: Category
    priority_reason: str = Field(description="Evidence for the priority, written before choosing it")
    priority: Priority
    requirement_ids: list[str]
    backlog_relation: Literal["new", "extends", "duplicate"]
    backlog_id: str | None = Field(description="Existing item ID, or null when relation is new")


class BacklogFinding(Strict):
    backlog_ids: list[str]
    issue: str
    suggestion: str


class PlanDraft(Strict):
    stories: list[StoryDraft]
    backlog_findings: list[BacklogFinding]


# ---- What the app works with and returns ----
class BacklogItem(BaseModel):
    id: str
    title: str
    description: str = ""
    status: str = ""
    priority: str = ""


class Requirement(RequirementDraft):
    id: str
    verified: bool  # True when source_quote really appears in the document


class Story(StoryDraft):
    id: str


class Check(BaseModel):
    level: Literal["error", "warning"]
    message: str


class Result(BaseModel):
    engine: str
    source_name: str
    summary: str
    requirements: list[Requirement]
    open_questions: list[str]
    out_of_scope: list[str]
    stories: list[Story]
    backlog_findings: list[BacklogFinding]
    checks: list[Check]
    markdown: str = ""

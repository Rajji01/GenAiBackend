"""The plan is a typed artifact, never free text (frozen decision #3).

The planner LLM must produce something this module can validate; anything it
can't becomes fallback_plan() — a garbled plan can never free-text its way
into execution. Budgets here CLAMP rather than reject: an over-ambitious but
parseable plan is a budget problem, not a parse problem, and the ceiling is
ours to enforce (caps-are-API, applied to LLM output)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Ceilings — the 15x-token-cost research finding turned into constants.
MAX_TASKS = 5
MAX_STEPS_PER_TASK = 6
DEFAULT_STEP_BUDGET = 4
DEFAULT_LLM_CALL_BUDGET = 25
DEFAULT_FETCH_BUDGET = 15


class PlanTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["searcher", "reader"]
    brief: str = Field(min_length=1, max_length=2000)
    step_budget: int = Field(default=DEFAULT_STEP_BUDGET, ge=1)

    @field_validator("step_budget", mode="after")
    @classmethod
    def _clamp_steps(cls, v: int) -> int:
        # clamp, don't reject: the plan survives, the ceiling wins
        return min(v, MAX_STEPS_PER_TASK)


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tasks: list[PlanTask] = Field(min_length=1)

    @field_validator("tasks", mode="after")
    @classmethod
    def _clamp_tasks(cls, v: list[PlanTask]) -> list[PlanTask]:
        # an LLM proposing 12 sub-agents gets the first MAX_TASKS, not a retry
        # loop and not a crash — truncation IS the budget discipline
        return v[:MAX_TASKS]


class StepAction(BaseModel):
    """One executor-step decision from the sub-agent LLM. The DEFAULT action is
    finish_task — the safe default lifted from P6 ('a garbled step can never
    accidentally propose'): unparseable/empty LLM output degrades to finishing
    the task with what exists, never to a tool call it didn't clearly ask for."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["web_search", "fetch_url", "finish_task"] = "finish_task"
    args: dict = Field(default_factory=dict)
    note: str = Field(default="", max_length=2000)


def fallback_plan(question: str) -> Plan:
    """The safe default when the planner's output can't be validated: one
    searcher task on the raw question. A garbled plan degrades to the simplest
    legal plan — it never degrades to free text (P6's 'a garbled step can never
    accidentally propose', applied to planning)."""
    return Plan(tasks=[PlanTask(role="searcher", brief=question, step_budget=DEFAULT_STEP_BUDGET)])

import pytest
from pydantic import ValidationError

from deep_research.schemas import (
    DEFAULT_STEP_BUDGET,
    MAX_STEPS_PER_TASK,
    MAX_TASKS,
    Plan,
    PlanTask,
    fallback_plan,
)


def test_valid_plan_parses():
    plan = Plan.model_validate(
        {"tasks": [{"role": "searcher", "brief": "find X"}, {"role": "reader", "brief": "read Y"}]}
    )
    assert [t.role for t in plan.tasks] == ["searcher", "reader"]
    assert plan.tasks[0].step_budget == DEFAULT_STEP_BUDGET


def test_unknown_role_rejected():
    with pytest.raises(ValidationError):
        Plan.model_validate({"tasks": [{"role": "executor", "brief": "do things"}]})


def test_extra_fields_forbidden():
    # an LLM inventing fields must fail validation, not smuggle data through
    with pytest.raises(ValidationError):
        Plan.model_validate(
            {"tasks": [{"role": "searcher", "brief": "x", "tools": ["delete_everything"]}]}
        )


def test_step_budget_clamped_not_rejected():
    task = PlanTask.model_validate({"role": "searcher", "brief": "x", "step_budget": 999})
    assert task.step_budget == MAX_STEPS_PER_TASK


def test_task_list_truncated_to_ceiling():
    many = [{"role": "searcher", "brief": f"t{i}"} for i in range(MAX_TASKS + 7)]
    plan = Plan.model_validate({"tasks": many})
    assert len(plan.tasks) == MAX_TASKS
    assert plan.tasks[0].brief == "t0"  # truncation keeps the FIRST tasks


def test_empty_plan_rejected():
    with pytest.raises(ValidationError):
        Plan.model_validate({"tasks": []})


def test_fallback_plan_is_single_searcher_on_raw_question():
    plan = fallback_plan("why did X happen?")
    assert len(plan.tasks) == 1
    assert plan.tasks[0].role == "searcher"
    assert plan.tasks[0].brief == "why did X happen?"

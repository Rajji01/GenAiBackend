import json

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from deep_research.db import PlanTaskRow, ResearchRun, create_run, get_engine, session_scope
from deep_research.planner import plan_run
from deep_research.schemas import MAX_STEPS_PER_TASK, MAX_TASKS


def boom_llm(prompt):  # pragma: no cover - must never run on refused paths
    raise AssertionError("llm was called on a path that must not spend")


@pytest.fixture()
def engine():
    return get_engine("sqlite:///:memory:")


def _run(engine, llm_budget=10):
    with session_scope(engine) as s:
        return create_run(s, "why did X happen?", llm_budget, 5).id


def test_valid_plan_persisted_in_order(engine):
    run_id = _run(engine)
    reply = json.dumps(
        {"tasks": [
            {"role": "searcher", "brief": "find reports on X"},
            {"role": "reader", "brief": "read the primary source"},
        ]}
    )
    with Session(engine) as session:
        rows = plan_run(session, run_id, llm=lambda p: reply)
        assert [(r.task_index, r.role) for r in rows] == [(0, "searcher"), (1, "reader")]
        assert session.get(ResearchRun, run_id).status == "running"


def test_garbled_json_lands_on_fallback(engine):
    run_id = _run(engine)
    with Session(engine) as session:
        rows = plan_run(session, run_id, llm=lambda p: "sure! here is my plan: step one...")
        assert len(rows) == 1
        assert rows[0].role == "searcher"
        assert rows[0].brief == "why did X happen?"  # the RAW question, nothing invented


def test_schema_violation_lands_on_fallback(engine):
    run_id = _run(engine)
    reply = json.dumps({"tasks": [{"role": "executor", "brief": "take over"}]})
    with Session(engine) as session:
        rows = plan_run(session, run_id, llm=lambda p: reply)
        assert len(rows) == 1 and rows[0].role == "searcher"


def test_llm_explosion_degrades_not_fails(engine):
    run_id = _run(engine)

    def exploding(prompt):
        raise RuntimeError("provider down")

    with Session(engine) as session:
        rows = plan_run(session, run_id, llm=exploding)
        assert len(rows) == 1 and rows[0].role == "searcher"
        assert session.get(ResearchRun, run_id).status == "running"  # the run proceeds


def test_budget_refused_means_fallback_without_llm_call(engine):
    run_id = _run(engine, llm_budget=0)
    with Session(engine) as session:
        rows = plan_run(session, run_id, llm=boom_llm)  # boom proves zero spend
        assert len(rows) == 1 and rows[0].role == "searcher"


def test_overambitious_plan_clamped_into_rows(engine):
    run_id = _run(engine)
    reply = json.dumps(
        {"tasks": [{"role": "searcher", "brief": f"t{i}", "step_budget": 99} for i in range(12)]}
    )
    with Session(engine) as session:
        rows = plan_run(session, run_id, llm=lambda p: reply)
        assert len(rows) == MAX_TASKS
        assert all(r.step_budget == MAX_STEPS_PER_TASK for r in rows)


def test_replan_is_idempotent_and_free(engine):
    run_id = _run(engine)
    reply = json.dumps({"tasks": [{"role": "searcher", "brief": "find"}]})
    with Session(engine) as session:
        first = plan_run(session, run_id, llm=lambda p: reply)
        second = plan_run(session, run_id, llm=boom_llm)  # resume path: zero LLM spend
        assert [r.id for r in second] == [r.id for r in first]
        count = session.execute(select(func.count()).select_from(PlanTaskRow)).scalar_one()
        assert count == 1


def test_empty_tasks_reply_lands_on_fallback(engine):
    run_id = _run(engine)
    with Session(engine) as session:
        rows = plan_run(session, run_id, llm=lambda p: json.dumps({"tasks": []}))
        assert len(rows) == 1 and rows[0].role == "searcher"

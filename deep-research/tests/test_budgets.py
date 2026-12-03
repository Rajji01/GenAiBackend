import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from deep_research.budgets import reserve_fetch, reserve_llm_call
from deep_research.db import ResearchRun, create_run, get_engine, session_scope


@pytest.fixture()
def engine():
    return get_engine("sqlite:///:memory:")


def _new_run(engine, llm_budget: int, fetch_budget: int) -> int:
    with session_scope(engine) as session:
        return create_run(session, "q", llm_budget, fetch_budget).id


def test_reserve_increments_until_budget_then_refuses(engine):
    run_id = _new_run(engine, llm_budget=3, fetch_budget=1)
    with Session(engine) as session:
        grants = [reserve_llm_call(session, run_id) for _ in range(5)]
        assert grants == [True, True, True, False, False]
        used = session.execute(select(ResearchRun.llm_calls_used)).scalar_one()
        assert used == 3  # the counter can NEVER exceed the budget


def test_zero_budget_refuses_before_any_spend(engine):
    run_id = _new_run(engine, llm_budget=0, fetch_budget=0)
    with Session(engine) as session:
        assert reserve_llm_call(session, run_id) is False
        assert reserve_fetch(session, run_id) is False


def test_budgets_are_independent(engine):
    run_id = _new_run(engine, llm_budget=1, fetch_budget=2)
    with Session(engine) as session:
        assert reserve_llm_call(session, run_id) is True
        assert reserve_llm_call(session, run_id) is False  # llm exhausted...
        assert reserve_fetch(session, run_id) is True  # ...fetch untouched
        assert reserve_fetch(session, run_id) is True
        assert reserve_fetch(session, run_id) is False


def test_reservation_is_durable_immediately(engine):
    # checkpoint-then-execute for spend: the reservation commits BEFORE the
    # provider call, so a crash after reserve loses one unit, never a record
    run_id = _new_run(engine, llm_budget=2, fetch_budget=0)
    with Session(engine) as session:
        assert reserve_llm_call(session, run_id) is True
    with Session(engine) as fresh:
        used = fresh.execute(select(ResearchRun.llm_calls_used)).scalar_one()
        assert used == 1

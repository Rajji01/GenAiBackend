import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from deep_research.db import (
    AgentStep,
    PlanTaskRow,
    ResearchRun,
    Source,
    create_run,
    get_engine,
    save_source,
    session_scope,
)


@pytest.fixture()
def engine():
    return get_engine("sqlite:///:memory:")


def test_create_run_defaults(engine):
    with session_scope(engine) as session:
        run = create_run(session, "q?", llm_call_budget=10, fetch_budget=5)
        assert run.status == "planning"
        assert run.llm_calls_used == 0
        assert run.fetches_used == 0
        assert run.finished_at is None


def test_illegal_run_status_rejected_by_check(engine):
    with pytest.raises(IntegrityError):
        with session_scope(engine) as session:
            session.add(
                ResearchRun(question="q", status="vibing", llm_call_budget=1, fetch_budget=1)
            )
            session.flush()


def test_duplicate_task_index_rejected(engine):
    with pytest.raises(IntegrityError):
        with session_scope(engine) as session:
            run = create_run(session, "q", 1, 1)
            for _ in range(2):
                session.add(
                    PlanTaskRow(
                        run_id=run.id, task_index=0, role="searcher", brief="b", step_budget=3
                    )
                )
            session.flush()


def test_step_checkpoint_shape(engine):
    # action written first, observation NULL until executed - the resume marker
    with session_scope(engine) as session:
        run = create_run(session, "q", 1, 1)
        task = PlanTaskRow(run_id=run.id, task_index=0, role="reader", brief="b", step_budget=3)
        session.add(task)
        session.flush()
        step = AgentStep(task_id=task.id, step_index=0, action_json='{"tool":"fetch_url"}')
        session.add(step)
        session.flush()
        assert step.observation_json is None


def test_save_source_idempotent_by_content(engine):
    with session_scope(engine) as session:
        run = create_run(session, "q", 1, 1)
        a, created_a = save_source(session, run.id, "http://x/1", "same bytes")
        b, created_b = save_source(session, run.id, "http://x/2-mirror", "same bytes")
        assert created_a is True and created_b is False
        assert a.id == b.id
        rows = session.execute(select(Source)).scalars().all()
        assert len(rows) == 1


def test_in_memory_engine_shared_across_sessions(engine):
    with session_scope(engine) as session:
        create_run(session, "q", 1, 1)
    with Session(engine) as other:
        assert other.execute(select(ResearchRun)).scalars().one().question == "q"

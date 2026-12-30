import json

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from deep_research.db import (
    AgentStep,
    PlanTaskRow,
    ResearchRun,
    Source,
    create_run,
    get_engine,
    session_scope,
)
from deep_research.executor import claim_run, execute_run, execute_task, parse_step
from deep_research.schemas import StepAction
from deep_research.tools import FixtureFetchProvider, FixtureSearchProvider, SearchHit


@pytest.fixture()
def engine():
    return get_engine("sqlite:///:memory:")


SEARCH = FixtureSearchProvider(
    {"why did X happen?": [SearchHit(url="https://a.example/x", title="X report")]}
)
FETCH = FixtureFetchProvider({"https://a.example/x": "X happened because of Y."})

PLAN_ONE_SEARCHER = json.dumps(
    {"tasks": [{"role": "searcher", "brief": "find out why X happened", "step_budget": 4}]}
)


class ScriptedLLM:
    """Replies in order; counts calls. Running past the script is an error -
    pins EXACTLY how many LLM calls a path is allowed to make."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = 0

    def __call__(self, prompt):
        self.calls += 1
        if not self.replies:
            raise AssertionError("llm called more times than the test allows")
        return self.replies.pop(0)


def boom_llm(prompt):  # pragma: no cover - must never run on refused paths
    raise AssertionError("llm was called on a path that must not spend")


def _step(action, **args):
    return json.dumps({"action": action, "args": args})


def _run(engine, llm_budget=10, fetch_budget=5):
    with session_scope(engine) as s:
        return create_run(s, "why did X happen?", llm_budget, fetch_budget).id


def test_happy_path_search_fetch_finish(engine):
    run_id = _run(engine)
    llm = ScriptedLLM(
        [
            PLAN_ONE_SEARCHER,  # planner
            _step("web_search", query="why did X happen?"),
            _step("fetch_url", url="https://a.example/x"),
            _step("finish_task"),
        ]
    )
    with Session(engine) as session:
        result = execute_run(session, run_id, llm, SEARCH, FETCH)
        assert result["claimed"] and result["status"] == "finalizing"
        assert session.get(ResearchRun, run_id).status == "finalizing"
        steps = session.execute(select(AgentStep).order_by(AgentStep.step_index)).scalars().all()
        assert [json.loads(s.action_json)["action"] for s in steps] == [
            "web_search",
            "fetch_url",
            "finish_task",
        ]
        assert all(s.observation_json is not None for s in steps)
        source = session.execute(select(Source)).scalar_one()
        assert "because of Y" in source.content
        assert llm.calls == 4  # planner + 3 steps, nothing extra


def test_crash_resume_reexecutes_without_new_llm_spend(engine):
    """The crash-resume drill: a checkpointed step with NULL observation (the
    crash artifact) is re-executed through the one door with ZERO new LLM
    calls, and the checksum-idempotent source row never duplicates."""
    run_id = _run(engine)
    llm = ScriptedLLM([PLAN_ONE_SEARCHER, _step("fetch_url", url="https://a.example/x")])
    with Session(engine) as session:
        tasks = []
        from deep_research.planner import plan_run

        tasks = plan_run(session, run_id, llm)
        task = tasks[0]
        # simulate: decided + checkpointed, crashed before executing
        session.add(
            AgentStep(
                task_id=task.id,
                step_index=0,
                action_json=json.dumps({"action": "fetch_url", "args": {"url": "https://a.example/x"}}),
            )
        )
        session.commit()
        used_before = session.get(ResearchRun, run_id).llm_calls_used

    with Session(engine) as session:
        run = session.get(ResearchRun, run_id)
        task = session.execute(select(PlanTaskRow)).scalar_one()
        # resume: finish immediately after the recovered step
        resume_llm = ScriptedLLM([_step("finish_task")])
        assert claim_run(session, run_id, "tok-a")
        result = execute_task(session, run, task, resume_llm, SEARCH, FETCH, "tok-a")
        assert result["finished"]
        recovered = session.execute(
            select(AgentStep).where(AgentStep.step_index == 0)
        ).scalar_one()
        obs = json.loads(recovered.observation_json)
        assert obs["ok"] is True
        # recovery itself spent no LLM call; only the explicit next step did
        assert session.get(ResearchRun, run_id).llm_calls_used == used_before + 1
        assert len(session.execute(select(Source)).scalars().all()) == 1


def test_garbled_llm_step_defaults_to_finish(engine):
    run_id = _run(engine)
    llm = ScriptedLLM([PLAN_ONE_SEARCHER, "sure! I think I should search the web..."])
    with Session(engine) as session:
        result = execute_run(session, run_id, llm, SEARCH, FETCH)
        assert result["status"] == "finalizing"
        step = session.execute(select(AgentStep)).scalar_one()
        assert json.loads(step.action_json)["action"] == "finish_task"
        assert session.execute(select(Source)).scalar_one_or_none() is None  # nothing acted


def test_step_budget_forces_an_end(engine):
    run_id = _run(engine, llm_budget=20)
    plan = json.dumps(
        {"tasks": [{"role": "searcher", "brief": "loop forever", "step_budget": 3}]}
    )
    greedy = [_step("web_search", query="why did X happen?")] * 3
    llm = ScriptedLLM([plan] + greedy)  # script ends at the budget - extra calls would raise
    with Session(engine) as session:
        result = execute_run(session, run_id, llm, SEARCH, FETCH)
        assert result["status"] == "finalizing"
        steps = session.execute(select(AgentStep)).scalars().all()
        assert len(steps) == 3  # exactly the budget, no step 4
        assert llm.calls == 4  # planner + 3


def test_llm_budget_exhaustion_finishes_gracefully(engine):
    run_id = _run(engine, llm_budget=2)  # 1 planner + 1 step, then refused
    llm = ScriptedLLM([PLAN_ONE_SEARCHER, _step("web_search", query="why did X happen?")])
    with Session(engine) as session:
        result = execute_run(session, run_id, llm, SEARCH, FETCH)
        assert result["status"] == "finalizing"  # degrade to finalize, never crash
        assert session.get(ResearchRun, run_id).llm_calls_used == 2


def test_duplicate_resume_is_refused_with_zero_spend(engine):
    run_id = _run(engine)
    with Session(engine) as session:
        assert claim_run(session, run_id, "tok-a")
    with Session(engine) as session:
        result = execute_run(session, run_id, boom_llm, SEARCH, FETCH, executor_token="tok-b")
        assert result["claimed"] is False
        assert "steal" in result["hint"]
        assert session.get(ResearchRun, run_id).llm_calls_used == 0


def test_steal_takes_over_and_same_token_reclaims(engine):
    run_id = _run(engine)
    with Session(engine) as session:
        assert claim_run(session, run_id, "tok-a")
        assert claim_run(session, run_id, "tok-a")  # same owner re-claims fine
        assert not claim_run(session, run_id, "tok-b")
        assert claim_run(session, run_id, "tok-b", steal=True)  # explicit takeover
        assert not claim_run(session, run_id, "tok-a")  # the old owner is out


def test_stolen_mid_run_stops_before_next_spend(engine):
    run_id = _run(engine)

    class StealingLLM(ScriptedLLM):
        """After its first step reply, another executor steals the run."""

        def __init__(self, replies, engine, run_id):
            super().__init__(replies)
            self._engine = engine
            self._run_id = run_id

        def __call__(self, prompt):
            reply = super().__call__(prompt)
            if self.calls == 2:  # right after the first STEP decision is handed back
                with Session(self._engine) as s:
                    claim_run(s, self._run_id, "thief", steal=True)
            return reply

    llm = StealingLLM(
        [PLAN_ONE_SEARCHER, _step("web_search", query="why did X happen?")], engine, run_id
    )
    with Session(engine) as session:
        result = execute_run(session, run_id, llm, SEARCH, FETCH)
        assert result.get("stopped") == "ownership_lost"
        assert llm.calls == 2  # planner + 1 step; NO spend after the steal


def test_role_refusal_is_an_observation_not_a_crash(engine):
    run_id = _run(engine)
    plan = json.dumps({"tasks": [{"role": "reader", "brief": "read the source", "step_budget": 3}]})
    llm = ScriptedLLM(
        [
            plan,
            _step("web_search", query="not allowed for reader"),  # outside the menu
            _step("finish_task"),
        ]
    )
    with Session(engine) as session:
        result = execute_run(session, run_id, llm, SEARCH, FETCH)
        assert result["status"] == "finalizing"
        first = session.execute(
            select(AgentStep).where(AgentStep.step_index == 0)
        ).scalar_one()
        obs = json.loads(first.observation_json)
        assert obs["ok"] is False and "fetch_url" in obs["error"]  # names the REAL menu


def test_completed_run_rerun_spends_nothing(engine):
    run_id = _run(engine)
    llm = ScriptedLLM([PLAN_ONE_SEARCHER, _step("finish_task")])
    with Session(engine) as session:
        first = execute_run(session, run_id, llm, SEARCH, FETCH, executor_token="tok-a")
        assert first["status"] == "finalizing"
    with Session(engine) as session:
        again = execute_run(session, run_id, boom_llm, SEARCH, FETCH, executor_token="tok-a")
        assert again["status"] == "finalizing" and again["tasks_done"] == 1


def test_parse_step_safe_default():
    assert parse_step("").action == "finish_task"
    assert parse_step("{}").action == "finish_task"
    assert parse_step(json.dumps({"action": "fetch_url", "args": {"url": "u"}})).action == "fetch_url"
    # extra fields are garbage, not negotiation
    assert parse_step(json.dumps({"action": "fetch_url", "sudo": True})).action == "finish_task"


def test_exploding_llm_finishes_task(engine):
    run_id = _run(engine)

    calls = {"n": 0}

    def flaky(prompt):
        calls["n"] += 1
        if calls["n"] == 1:
            return PLAN_ONE_SEARCHER
        raise RuntimeError("provider died mid-run")

    with Session(engine) as session:
        result = execute_run(session, run_id, flaky, SEARCH, FETCH)
        assert result["status"] == "finalizing"
        step = session.execute(select(AgentStep)).scalar_one()
        assert json.loads(step.action_json)["action"] == "finish_task"

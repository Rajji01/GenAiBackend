import json

import pytest
from sqlalchemy.orm import Session

from deep_research.critic import CriticScan, critique, verify_conflict_findings
from deep_research.db import ResearchRun, create_run, get_engine, save_source, session_scope


def boom_llm(prompt):  # pragma: no cover - must never run on zero-spend paths
    raise AssertionError("llm was called on a path that must not spend")


@pytest.fixture()
def engine():
    return get_engine("sqlite:///:memory:")


A_CONTENT = "The outage was caused by a config push at 09:12."
B_CONTENT = "Logs show the outage began before any config change that day."


def _two_source_run(engine, llm_budget=10):
    with session_scope(engine) as s:
        run = create_run(s, "what caused the outage?", llm_budget, 5)
        a, _ = save_source(s, run.id, "https://a.example", A_CONTENT)
        b, _ = save_source(s, run.id, "https://b.example", B_CONTENT)
        return run.id, a.id, b.id


def _synth_reply(a_id, b_id):
    return json.dumps(
        {
            "summary": "Accounts of the outage cause disagree.",
            "claims": [
                {"text": "A config push caused it", "citations": [{"source_id": a_id, "quote": "config push at 09:12"}]},
                {"text": "It started before any config change", "citations": [{"source_id": b_id, "quote": "began before any config change"}]},
                {"text": "It was definitely DNS", "citations": [{"source_id": a_id, "quote": "it was DNS"}]},
            ],
        }
    )


def _conflict_reply(a_id, b_id):
    return json.dumps(
        {
            "conflicts": [
                {
                    "topic": "whether the config push caused the outage",
                    "side_a": {"source_id": a_id, "quote": "caused by a config push"},
                    "side_b": {"source_id": b_id, "quote": "began before any config change"},
                }
            ]
        }
    )


class TwoStageLLM:
    """First call = synthesizer, second = critic."""

    def __init__(self, synth, critic):
        self.replies = [synth, critic]
        self.calls = 0

    def __call__(self, prompt):
        self.calls += 1
        return self.replies.pop(0)


def test_verdicts_are_code_and_conflict_surfaces(engine):
    run_id, a_id, b_id = _two_source_run(engine)
    llm = TwoStageLLM(_synth_reply(a_id, b_id), _conflict_reply(a_id, b_id))
    with Session(engine) as session:
        report = critique(session, run_id, llm)
        critic = json.loads(report.critic_json)
        assert [v["verdict"] for v in critic["verdicts"]] == [
            "supported",
            "supported",
            "unsupported",  # phantom quote -> unsupported by ARITHMETIC
        ]
        assert len(critic["conflicts"]) == 1
        conflict = critic["conflicts"][0]
        assert conflict["marker"] == "sources disagree"
        assert {conflict["side_a"]["source_id"], conflict["side_b"]["source_id"]} == {a_id, b_id}
        assert critic["conflict_scan"] == "done"
        run = session.get(ResearchRun, run_id)
        assert run.status == "done" and run.finished_at is not None


def test_invented_conflict_evidence_is_dropped(engine):
    run_id, a_id, b_id = _two_source_run(engine)
    bad = json.dumps(
        {
            "conflicts": [
                {
                    "topic": "made up",
                    "side_a": {"source_id": a_id, "quote": "caused by a config push"},
                    "side_b": {"source_id": b_id, "quote": "this quote exists nowhere"},
                }
            ]
        }
    )
    llm = TwoStageLLM(_synth_reply(a_id, b_id), bad)
    with Session(engine) as session:
        critic = json.loads(critique(session, run_id, llm).critic_json)
        assert critic["conflicts"] == []
        assert critic["dropped_conflicts"] == 1


def test_same_source_both_sides_is_not_a_conflict():
    scan = CriticScan.model_validate(
        {
            "conflicts": [
                {
                    "topic": "self-contradiction claim",
                    "side_a": {"source_id": 1, "quote": "config push"},
                    "side_b": {"source_id": 1, "quote": "config push"},
                }
            ]
        }
    )
    kept, dropped = verify_conflict_findings({1: "config push happened"}, scan)
    assert kept == [] and dropped == 1


def test_single_source_skips_scan_without_llm(engine):
    with session_scope(engine) as s:
        run = create_run(s, "q?", 10, 5)
        a, _ = save_source(s, run.id, "https://a.example", A_CONTENT)
        run_id, a_id = run.id, a.id
    synth = json.dumps(
        {
            "summary": "s",
            "claims": [{"text": "t", "citations": [{"source_id": a_id, "quote": "config push"}]}],
        }
    )
    # script holds ONLY the synthesizer reply - a critic call would blow the script
    replies = [synth]

    def llm(prompt):
        return replies.pop(0)

    with Session(engine) as session:
        critic = json.loads(critique(session, run_id, llm).critic_json)
        assert critic["conflict_scan"].startswith("skipped: fewer than 2 sources")
        assert critic["verdicts"][0]["verdict"] == "supported"  # the code half still ships


def test_budget_refusal_ships_verdicts_without_scan(engine):
    run_id, a_id, b_id = _two_source_run(engine, llm_budget=1)  # synthesizer eats the only call
    replies = [_synth_reply(a_id, b_id)]

    def llm(prompt):
        return replies.pop(0)

    with Session(engine) as session:
        critic = json.loads(critique(session, run_id, llm).critic_json)
        assert critic["conflict_scan"] == "skipped: llm budget exhausted"
        assert len(critic["verdicts"]) == 3


def test_garbled_critic_degrades_not_crashes(engine):
    run_id, a_id, b_id = _two_source_run(engine)
    llm = TwoStageLLM(_synth_reply(a_id, b_id), "I found several interesting conflicts!")
    with Session(engine) as session:
        critic = json.loads(critique(session, run_id, llm).critic_json)
        assert critic["conflict_scan"] == "degraded: critic output unusable"
        assert critic["conflicts"] == []
        assert session.get(ResearchRun, run_id).status == "done"  # the run still closes


def test_existing_critic_returns_with_zero_spend(engine):
    run_id, a_id, b_id = _two_source_run(engine)
    llm = TwoStageLLM(_synth_reply(a_id, b_id), _conflict_reply(a_id, b_id))
    with Session(engine) as session:
        critique(session, run_id, llm)
    with Session(engine) as session:
        report = critique(session, run_id, boom_llm)
        assert json.loads(report.critic_json)["conflict_scan"] == "done"

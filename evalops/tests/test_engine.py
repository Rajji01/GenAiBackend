import json

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from evalops import datasets as ds
from evalops.db import Result, get_engine, session_scope
from evalops.gate import evaluate
from evalops.runner import resolve_scorers, run_dataset
from evalops.schemas import DatasetIn


@pytest.fixture()
def engine():
    return get_engine("sqlite+pysqlite:///:memory:")


def _dataset(name="demo", expected_b="beta"):
    return DatasetIn.model_validate(
        {
            "name": name,
            "cases": [
                {"key": "a", "input": {"q": "alpha"}, "expected": "alpha"},
                {"key": "b", "input": {"q": "beta"}, "expected": expected_b},
            ],
        }
    )


def echo_task(case_input):
    return case_input["q"]


def test_register_is_checksum_idempotent(engine):
    with session_scope(engine) as session:
        row1, created1 = ds.register(session, _dataset())
        row2, created2 = ds.register(session, _dataset())
        assert created1 and not created2
        assert row1.id == row2.id and row2.version == 1


def test_edited_content_bumps_version_old_rows_untouched(engine):
    with session_scope(engine) as session:
        row1, _ = ds.register(session, _dataset())
        row2, created = ds.register(session, _dataset(expected_b="BETA-EDITED"))
        assert created and row2.version == 2 and row2.id != row1.id


def test_duplicate_case_keys_fail_at_validation():
    with pytest.raises(ValidationError, match="duplicate case key"):
        DatasetIn.model_validate(
            {"name": "x", "cases": [{"key": "a", "input": 1}, {"key": "a", "input": 2}]}
        )


def test_typo_field_fails_loudly():
    with pytest.raises(ValidationError):
        DatasetIn.model_validate(
            {"name": "x", "cases": [{"key": "a", "input": 1, "expceted": "oops"}]}
        )


def test_run_persists_results_and_summary(engine):
    with session_scope(engine) as session:
        row, _ = ds.register(session, _dataset())
        summary, outcomes = run_dataset(session, row, echo_task, "echo", ["exact"])
        assert summary.total == 2 and summary.passed == 2 and summary.pass_rate == 1.0
        assert summary.means["exact"] == 1.0
        stored = session.execute(select(Result).where(Result.run_id == summary.run_id)).scalars().all()
        assert len(stored) == 2 and all(r.passed for r in stored)
        assert json.loads(stored[0].scores_json)["exact"]["value"] == 1.0


def test_exploding_case_is_a_result_not_a_crash(engine):
    def flaky(case_input):
        if case_input["q"] == "beta":
            raise RuntimeError("provider down")
        return case_input["q"]

    with session_scope(engine) as session:
        row, _ = ds.register(session, _dataset())
        summary, outcomes = run_dataset(session, row, flaky, "flaky", ["exact"])
        assert summary.total == 2 and summary.passed == 1 and summary.errored == 1
        assert summary.pass_rate == 0.5  # errored case stays in the denominator
        bad = [oc for oc in outcomes if oc.error][0]
        assert bad.error == "RuntimeError" and bad.min_score is None and not bad.passed


def test_unknown_scorer_fails_before_any_task_call():
    with pytest.raises(ValueError, match="unknown scorer"):
        resolve_scorers(["exact", "vibes"])


def _run(engine, task, scorers=("exact",)):
    with session_scope(engine) as session:
        row, _ = ds.register(session, _dataset())
        return run_dataset(session, row, task, "t", list(scorers))


def test_gate_passes_clean_run(engine):
    summary, outcomes = _run(engine, echo_task)
    verdict = evaluate(summary, outcomes, {"pass_rate": 1.0, "mean.exact": 1.0}, per_case_floor=0.5)
    assert verdict.passed


def test_gate_fails_closed_on_unknown_metric(engine):
    summary, outcomes = _run(engine, echo_task)
    verdict = evaluate(summary, outcomes, {"mean.faithfulness": 0.9})
    assert not verdict.passed
    check = verdict.checks[0]
    assert check.actual is None and "fail-closed" in check.detail


def test_gate_per_case_floor_catches_what_the_mean_hides(engine):
    def half_wrong(case_input):
        return case_input["q"] if case_input["q"] == "alpha" else "WRONG"

    summary, outcomes = _run(engine, half_wrong)
    # mean-only gate at 0.5 would pass; the floor refuses
    loose = evaluate(summary, outcomes, {"mean.exact": 0.5})
    assert loose.passed
    floored = evaluate(summary, outcomes, {"mean.exact": 0.5}, per_case_floor=0.5)
    assert not floored.passed
    floor_check = [c for c in floored.checks if c.name == "per_case_floor"][0]
    assert "b min_score" in floor_check.detail


def test_gate_errored_case_breaches_even_without_floor(engine):
    def boom(case_input):
        raise ValueError("bad input")

    summary, outcomes = _run(engine, boom)
    verdict = evaluate(summary, outcomes, {"pass_rate": 0.0})
    assert not verdict.passed
    assert any(c.name == "no_errored_cases" for c in verdict.checks)

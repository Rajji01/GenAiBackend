"""The runner: task x cases x scorers -> persisted run + per-case results.
An exploding case (task OR scorer) is a RESULT, not a crash (frozen decision #4):
error class recorded, passed=False, the suite keeps running."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from evalops.db import Case, Dataset, Result, Run, utcnow
from evalops.metrics import SCORERS


@dataclass(frozen=True)
class CaseOutcome:
    key: str
    passed: bool
    min_score: float | None  # None when the case errored (unjudgeable, never fake 0.0)
    error: str | None
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class RunSummary:
    run_id: int
    dataset_name: str
    dataset_version: int
    task_name: str
    total: int
    passed: int
    errored: int
    pass_rate: float
    means: dict[str, float] = field(default_factory=dict)


def resolve_scorers(names: list[str]) -> dict[str, Callable[[object, object], Any]]:
    """Unknown scorer fails BEFORE any task call — don't spend on a typo."""
    unknown = [n for n in names if n not in SCORERS]
    if unknown:
        raise ValueError(f"unknown scorer(s): {unknown}; available: {sorted(SCORERS)}")
    if not names:
        raise ValueError("at least one scorer is required")
    return {n: SCORERS[n] for n in names}


def run_dataset(
    session: Session,
    dataset_row: Dataset,
    task: Callable[[Any], Any],
    task_name: str,
    scorer_names: list[str],
    judge: Callable[[Any, Any], Any] | None = None,
    judge_name: str | None = None,
) -> tuple[RunSummary, list[CaseOutcome]]:
    """`judge` is an optional extra scorer `judge(case_input, output) -> bool`,
    recorded as `judge:<name>`. A judge may SCORE any run; it may GATE only
    through a stored passing calibration — that check lives in the gate command,
    not here."""
    scorers = resolve_scorers(scorer_names)
    if judge is not None and not judge_name:
        raise ValueError("judge_name is required when a judge is provided")
    judge_key = f"judge:{judge_name}" if judge is not None else None

    cases = session.execute(
        select(Case).where(Case.dataset_id == dataset_row.id).order_by(Case.id)
    ).scalars().all()

    recorded_scorers = scorer_names + ([judge_key] if judge_key else [])
    run = Run(dataset_id=dataset_row.id, task_name=task_name, scorers_json=json.dumps(recorded_scorers))
    session.add(run)
    session.flush()

    outcomes: list[CaseOutcome] = []
    sums: dict[str, float] = {n: 0.0 for n in scorers}
    if judge_key:
        sums[judge_key] = 0.0
    passed_count = 0
    errored_count = 0

    for case in cases:
        case_input = json.loads(case.input_json)
        expected = None if case.expected_json is None else json.loads(case.expected_json)

        started = time.perf_counter()
        output: Any = None
        error: str | None = None
        try:
            output = task(case_input)
        except Exception as exc:  # degrade-not-fail: the error IS the result
            error = type(exc).__name__
        latency_ms = int((time.perf_counter() - started) * 1000)

        scores: dict[str, dict[str, Any]] = {}
        reasons: list[str] = []
        case_passed = error is None
        min_score: float | None = None if error is not None else 1.0

        if error is None:
            for name, fn in scorers.items():
                try:
                    s = fn(output, expected)
                except Exception as exc:
                    error = f"scorer:{name}:{type(exc).__name__}"
                    case_passed = False
                    min_score = None
                    reasons.append(f"{name}: {exc}")
                    break
                scores[name] = {"value": s.value, "passed": s.passed, "reason": s.reason}
                sums[name] += s.value
                if not s.passed:
                    case_passed = False
                    if s.reason:
                        reasons.append(f"{name}: {s.reason}")
                min_score = s.value if min_score is None else min(min_score, s.value)

        if error is None and judge is not None:
            try:
                verdict = judge(case_input, output)
            except Exception as exc:  # judge explosion = errored case, same as a scorer
                error = f"judge:{judge_name}:{type(exc).__name__}"
                case_passed = False
                min_score = None
                reasons.append(f"{judge_key}: {exc}")
            else:
                if not isinstance(verdict, bool):
                    # "yes" would be silently truthy = fake data (same rule as calibration)
                    error = f"judge:{judge_name}:non_bool:{type(verdict).__name__}"
                    case_passed = False
                    min_score = None
                    reasons.append(f"{judge_key}: returned {type(verdict).__name__}, not bool")
                else:
                    value = 1.0 if verdict else 0.0
                    scores[judge_key] = {"value": value, "passed": verdict, "reason": ""}
                    sums[judge_key] += value
                    if not verdict:
                        case_passed = False
                        reasons.append(f"{judge_key}: judge rejected")
                    min_score = value if min_score is None else min(min_score, value)

        if error is not None:
            errored_count += 1
        elif case_passed:
            passed_count += 1

        session.add(
            Result(
                run_id=run.id,
                case_id=case.id,
                output_json=None if output is None else json.dumps(output, ensure_ascii=False, default=str),
                scores_json=json.dumps(scores),
                passed=case_passed,
                latency_ms=latency_ms,
                error=error,
            )
        )
        outcomes.append(CaseOutcome(case.case_key, case_passed, min_score, error, tuple(reasons)))

    total = len(cases)
    # errored cases stay in every denominator: a crashed eval proves nothing (fail-closed)
    means = {n: (sums[n] / total if total else 0.0) for n in sums}
    summary = RunSummary(
        run_id=run.id,
        dataset_name=dataset_row.name,
        dataset_version=dataset_row.version,
        task_name=task_name,
        total=total,
        passed=passed_count,
        errored=errored_count,
        pass_rate=(passed_count / total if total else 0.0),
        means=means,
    )
    run.finished_at = utcnow()
    run.summary_json = json.dumps(
        {
            "total": summary.total,
            "passed": summary.passed,
            "errored": summary.errored,
            "pass_rate": summary.pass_rate,
            "means": summary.means,
        }
    )
    session.flush()
    return summary, outcomes

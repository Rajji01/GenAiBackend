"""Judge seam + calibration run (Phase 3). EvalOps never imports a provider SDK:
a judge is a plain callable `judge(case_input, output) -> bool` loaded through the
same module:function / file.py:function seam tasks use. Whatever LLM (or regex)
sits inside is the user's business.

The cage shipped before the animal (walk 144): a judge earns gating power ONLY
through `calibration.can_gate`, and this module is the machine that produces the
evidence can_gate judges — run the judge over human-labeled examples, measure
agreement, store the report. Fail-closed: a judge that errors, or returns
anything but a real bool, produces a CANNOT-GATE verdict, never a shrug."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from evalops.calibration import (
    MIN_AGREEMENT_DEFAULT,
    MIN_LABELS_DEFAULT,
    AgreementReport,
    agreement,
    can_gate,
)


class LabelIn(BaseModel):
    """One human-labeled example: the judge sees (input, output); the human
    verdict is the ground truth the judge is measured against."""

    model_config = ConfigDict(extra="forbid")

    input: Any
    output: Any
    human: bool
    note: str = ""


class LabelsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    labels: list[LabelIn] = Field(min_length=1)


def load_labels(path: str | Path) -> LabelsIn:
    raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))  # BOM-tolerant (Windows tooling)
    return LabelsIn.model_validate(raw)


@dataclass(frozen=True)
class CalibrationResult:
    total: int
    judged: int  # labels the judge produced a real bool for
    errors: dict[str, int]  # error class -> count (exceptions and non-bool returns)
    report: AgreementReport | None  # None when zero labels were judgeable


def run_calibration(
    judge: Callable[[Any, Any], Any],
    labels: list[LabelIn],
) -> CalibrationResult:
    """Run the judge over every labeled example. An exploding label is recorded
    and excluded from the agreement math (never counted as agree OR disagree —
    both would be fake data); a non-bool return is an error too, because a judge
    answering "yes" would be silently truthy and silently wrong."""
    judge_votes: list[bool] = []
    human_votes: list[bool] = []
    errors: dict[str, int] = {}

    for label in labels:
        try:
            verdict = judge(label.input, label.output)
        except Exception as exc:  # noqa: BLE001 - error class is the record
            errors[type(exc).__name__] = errors.get(type(exc).__name__, 0) + 1
            continue
        if not isinstance(verdict, bool):
            key = f"non_bool:{type(verdict).__name__}"
            errors[key] = errors.get(key, 0) + 1
            continue
        judge_votes.append(verdict)
        human_votes.append(label.human)

    report = agreement(judge_votes, human_votes) if judge_votes else None
    return CalibrationResult(total=len(labels), judged=len(judge_votes), errors=errors, report=report)


def calibration_verdict(
    result: CalibrationResult,
    min_labels: int = MIN_LABELS_DEFAULT,
    min_agreement: float = MIN_AGREEMENT_DEFAULT,
) -> tuple[bool, str]:
    """Fail-closed on top of can_gate: ANY judge error refuses outright — a
    judge that explodes on some inputs cannot be trusted to gate, however good
    its agreement looks on the inputs it survived."""
    if result.report is None:
        return False, "judge produced zero usable verdicts"
    if result.errors:
        failed = result.total - result.judged
        detail = ", ".join(f"{k}x{v}" for k, v in sorted(result.errors.items()))
        return False, f"judge errored on {failed}/{result.total} labels ({detail}) - fix the judge before trusting it"
    return can_gate(result.report, min_labels=min_labels, min_agreement=min_agreement)


def latest_calibration(session: Session, judge_name: str):
    """The LATEST calibration decides, not any historical pass: a judge that
    lost calibration after a rubric/model change must lose gating power with it."""
    from evalops.db import JudgeCalibration  # local import: db depends on nothing here

    return session.execute(
        select(JudgeCalibration)
        .where(JudgeCalibration.judge_name == judge_name)
        .order_by(JudgeCalibration.id.desc())
        .limit(1)
    ).scalars().first()

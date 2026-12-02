"""Judge calibration math (Phase 3 foundation). Stdlib only.

The product rule (walk-10, now code): an LLM judge may only GATE releases after
its agreement with human labels is measured — `can_gate` is the only door, and
it refuses on too-few labels or too-low agreement. Kappa goes None when the
label distribution makes it undefined (never a fake 0.0 or 1.0)."""

from __future__ import annotations

from dataclasses import dataclass

MIN_LABELS_DEFAULT = 30  # below this, agreement is an anecdote, not a measurement
MIN_AGREEMENT_DEFAULT = 0.85


@dataclass(frozen=True)
class AgreementReport:
    n: int
    agreement_rate: float
    kappa: float | None  # None = undefined (degenerate label distribution), never faked
    tp: int  # judge pass, human pass
    tn: int  # judge fail, human fail
    fp: int  # judge pass, human fail  <- the dangerous quadrant: judge waves bad work through
    fn: int  # judge fail, human pass


def agreement(judge: list[bool], human: list[bool]) -> AgreementReport:
    if len(judge) != len(human):
        raise ValueError(f"label lists differ in length: {len(judge)} vs {len(human)}")
    if not judge:
        raise ValueError("cannot measure agreement on zero labels")

    tp = sum(1 for j, h in zip(judge, human) if j and h)
    tn = sum(1 for j, h in zip(judge, human) if not j and not h)
    fp = sum(1 for j, h in zip(judge, human) if j and not h)
    fn = sum(1 for j, h in zip(judge, human) if not j and h)
    n = len(judge)

    po = (tp + tn) / n
    judge_yes = (tp + fp) / n
    human_yes = (tp + fn) / n
    pe = judge_yes * human_yes + (1 - judge_yes) * (1 - human_yes)
    kappa = None if pe == 1.0 else (po - pe) / (1 - pe)

    return AgreementReport(n=n, agreement_rate=po, kappa=kappa, tp=tp, tn=tn, fp=fp, fn=fn)


def can_gate(
    report: AgreementReport,
    min_labels: int = MIN_LABELS_DEFAULT,
    min_agreement: float = MIN_AGREEMENT_DEFAULT,
) -> tuple[bool, str]:
    """The structural rule: a judge without a measured human-agreement number
    cannot gate anyone. Returns (allowed, reason)."""
    if report.n < min_labels:
        return False, f"only {report.n} labeled examples; calibration needs >= {min_labels}"
    if report.agreement_rate < min_agreement:
        return False, (
            f"judge-human agreement {report.agreement_rate:.2f} < {min_agreement:.2f}; "
            f"fp={report.fp} (judge approved what humans rejected) - recalibrate the rubric first"
        )
    return True, f"calibrated: n={report.n}, agreement={report.agreement_rate:.2f}, kappa={report.kappa}"

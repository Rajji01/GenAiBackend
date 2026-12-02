"""The gate: fail-closed release check (frozen decision #5).
- unknown threshold metric -> FAIL (a typo must never pass a release)
- errored case -> floor breach (a crashed eval proves nothing)
- per-case floor: one bad case fails the gate even when the mean clears it
"""

from __future__ import annotations

from dataclasses import dataclass

from evalops.runner import CaseOutcome, RunSummary


@dataclass(frozen=True)
class GateCheck:
    name: str
    threshold: float
    actual: float | None  # None = metric missing from the run
    ok: bool
    detail: str = ""


@dataclass(frozen=True)
class GateVerdict:
    passed: bool
    checks: tuple[GateCheck, ...]


def _lookup(summary: RunSummary, metric: str) -> float | None:
    if metric == "pass_rate":
        return summary.pass_rate
    if metric.startswith("mean."):
        return summary.means.get(metric.removeprefix("mean."))
    return None


def evaluate(
    summary: RunSummary,
    outcomes: list[CaseOutcome],
    thresholds: dict[str, float],
    per_case_floor: float | None = None,
) -> GateVerdict:
    checks: list[GateCheck] = []

    for metric, threshold in thresholds.items():
        actual = _lookup(summary, metric)
        if actual is None:
            checks.append(GateCheck(metric, threshold, None, False, "metric not present in this run (fail-closed)"))
        else:
            checks.append(GateCheck(metric, threshold, actual, actual >= threshold))

    if per_case_floor is not None:
        breaches: list[str] = []
        for oc in outcomes:
            if oc.error is not None:
                breaches.append(f"{oc.key} errored ({oc.error})")
            elif oc.min_score is not None and oc.min_score < per_case_floor:
                breaches.append(f"{oc.key} min_score {oc.min_score:.2f} < floor")
        checks.append(
            GateCheck(
                "per_case_floor",
                per_case_floor,
                None if breaches else per_case_floor,
                not breaches,
                "; ".join(breaches[:5]),
            )
        )
    else:
        # even without a floor, errored cases must not slip through a mean-only gate
        errored = [oc.key for oc in outcomes if oc.error is not None]
        if errored:
            checks.append(
                GateCheck("no_errored_cases", 0.0, float(len(errored)), False, f"errored: {', '.join(errored[:5])}")
            )

    return GateVerdict(all(c.ok for c in checks), tuple(checks))

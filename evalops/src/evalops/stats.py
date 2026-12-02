"""Statistical honesty (Phase 5, stdlib-only): two runs differ — is it real or
noise? The OSS leaders show you two numbers and let you fool yourself; EvalOps
answers with a PAIRED comparison and a bootstrap confidence interval.

Why paired: both runs graded the SAME cases (checksum-versioned datasets make
that provable), so per-case differences cancel out case difficulty — comparing
raw means would drown a real 3% improvement in hard-case variance.

Honesty rules, same family as can_gate:
- too few pairs -> significant is None, never a fake yes/no (a CI from 3 cases
  is numerology);
- a case errored in EITHER run is excluded from the pairing and REPORTED —
  counting it as 0 would be fake data;
- the resampling RNG is seeded -> the same command prints the same CI (a CI
  that changes between CI runs would gate releases by coin flip)."""

from __future__ import annotations

import random
from dataclasses import dataclass

MIN_PAIRS_DEFAULT = 10  # below this, a bootstrap CI is an anecdote with error bars
RESAMPLES_DEFAULT = 2000


@dataclass(frozen=True)
class PairwiseReport:
    n_pairs: int
    excluded: int  # cases unjudgeable in either run (errored / metric missing)
    mean_a: float
    mean_b: float
    diff: float  # mean_b - mean_a
    ci_low: float
    ci_high: float
    resamples: int
    seed: int
    significant: bool | None  # None = too few pairs to call (never faked)


def bootstrap_diff_ci(
    diffs: list[float],
    resamples: int = RESAMPLES_DEFAULT,
    seed: int = 0,
    alpha: float = 0.05,
) -> tuple[float, float]:
    """Percentile bootstrap CI for the mean of `diffs`. Seeded = reproducible."""
    if not diffs:
        raise ValueError("cannot bootstrap zero paired differences")
    rng = random.Random(seed)
    n = len(diffs)
    means: list[float] = []
    for _ in range(resamples):
        total = 0.0
        for _ in range(n):
            total += diffs[rng.randrange(n)]
        means.append(total / n)
    means.sort()
    lo_idx = int((alpha / 2) * resamples)
    hi_idx = min(resamples - 1, int((1 - alpha / 2) * resamples))
    return means[lo_idx], means[hi_idx]


def pairwise(
    a_values: list[float],
    b_values: list[float],
    excluded: int = 0,
    resamples: int = RESAMPLES_DEFAULT,
    seed: int = 0,
    min_pairs: int = MIN_PAIRS_DEFAULT,
) -> PairwiseReport:
    if len(a_values) != len(b_values):
        raise ValueError(f"paired value lists differ in length: {len(a_values)} vs {len(b_values)}")
    if not a_values:
        raise ValueError("no judgeable paired cases - nothing to compare")

    n = len(a_values)
    diffs = [b - a for a, b in zip(a_values, b_values)]
    mean_a = sum(a_values) / n
    mean_b = sum(b_values) / n
    ci_low, ci_high = bootstrap_diff_ci(diffs, resamples=resamples, seed=seed)

    significant: bool | None
    if n < min_pairs:
        significant = None  # too thin to call - the can_gate posture, again
    else:
        significant = not (ci_low <= 0.0 <= ci_high)

    return PairwiseReport(
        n_pairs=n,
        excluded=excluded,
        mean_a=mean_a,
        mean_b=mean_b,
        diff=mean_b - mean_a,
        ci_low=ci_low,
        ci_high=ci_high,
        resamples=resamples,
        seed=seed,
        significant=significant,
    )

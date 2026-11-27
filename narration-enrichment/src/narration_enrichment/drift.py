"""
Walk 41 — prediction-drift monitor: the distribution is the signal.

W39 (shadow) and W40 (prompt versions) cover changes WE make. This
covers the change nobody announces: the provider silently updates the
model behind the same name, the customer's traffic mix shifts, a prompt
regression slips through — and enrichment quality moves while every
request individually looks fine. Nobody reads ten thousand rows; the
CATEGORY DISTRIBUTION is the one line that moves when any of it happens.
This is the MLOps "prediction drift" monitor, sized honestly for this
system (§3-7): categories are already discrete bins, so no binning
strategy, no sketches — one windowed GROUP BY against a baseline.

Metric: PSI (Population Stability Index) — the industry-standard drift
number for categorical distributions:

    PSI = Σ (cur_i − base_i) · ln(cur_i / base_i)      over categories i

with Laplace smoothing so a category seen in one window but not the
other contributes a large-but-finite term instead of ±infinity. The
standard reading (and our verdict vocabulary):

    < 0.10        stable     — noise
    0.10 – 0.25   moderate   — investigate (check /ops/llm prompt
                               versions + model first: W40's changepoint)
    ≥ 0.25        major      — the distribution genuinely moved; page

Honesty rules (the /stats lineage): either window below DRIFT_MIN_ROWS
→ verdict None, psi None — "insufficient evidence", never a fake
"stable". The baseline window ends where the current window begins, so
today's drift never contaminates its own reference.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from narration_enrichment.config import get_settings
from narration_enrichment.db import get_category_counts_between, get_embeddings_between

# The standard PSI thresholds — named, not magic.
PSI_MODERATE = 0.10
PSI_MAJOR = 0.25

VERDICT_STABLE = "stable"
VERDICT_MODERATE = "moderate"
VERDICT_MAJOR = "major"


@dataclass(frozen=True)
class CategoryShare:
    category: str
    baseline_share: float
    current_share: float
    psi_contribution: float


@dataclass(frozen=True)
class DriftReport:
    baseline_rows: int
    current_rows: int
    min_rows: int
    psi: float | None
    verdict: str | None  # None = insufficient evidence, never fake-stable
    categories: list[CategoryShare]


def compute_psi(
    baseline: dict[str, int], current: dict[str, int]
) -> tuple[float, list[CategoryShare]]:
    """Pure function over two count dicts. Laplace smoothing: every
    category present in EITHER window gets +1 in BOTH, so ln() never
    sees a zero and a brand-new category reads as a big contribution,
    not a crash."""
    categories = sorted(set(baseline) | set(current))
    base_total = sum(baseline.get(c, 0) + 1 for c in categories)
    cur_total = sum(current.get(c, 0) + 1 for c in categories)

    psi = 0.0
    shares: list[CategoryShare] = []
    for c in categories:
        b = (baseline.get(c, 0) + 1) / base_total
        q = (current.get(c, 0) + 1) / cur_total
        contribution = (q - b) * math.log(q / b)
        psi += contribution
        shares.append(CategoryShare(
            category=c,
            baseline_share=round(b, 4),
            current_share=round(q, 4),
            psi_contribution=round(contribution, 4),
        ))
    # Largest movers first — the category an operator looks at.
    shares.sort(key=lambda s: s.psi_contribution, reverse=True)
    return psi, shares


def verdict_for(psi: float) -> str:
    if psi >= PSI_MAJOR:
        return VERDICT_MAJOR
    if psi >= PSI_MODERATE:
        return VERDICT_MODERATE
    return VERDICT_STABLE


def build_report(db: Session, now: datetime | None = None) -> DriftReport:
    """Current window = the last 24h; baseline = the DRIFT_BASELINE_DAYS
    before it (ending where current begins — the baseline must not
    contain the drift it is the reference for)."""
    settings = get_settings()
    now = now or datetime.now(timezone.utc)
    current_start = now - timedelta(days=1)
    baseline_start = current_start - timedelta(days=settings.drift_baseline_days)

    baseline = dict(get_category_counts_between(db, baseline_start, current_start))
    current = dict(get_category_counts_between(db, current_start, now))
    baseline_rows = sum(baseline.values())
    current_rows = sum(current.values())

    if baseline_rows < settings.drift_min_rows or current_rows < settings.drift_min_rows:
        return DriftReport(
            baseline_rows=baseline_rows,
            current_rows=current_rows,
            min_rows=settings.drift_min_rows,
            psi=None,
            verdict=None,
            categories=[],
        )

    psi, shares = compute_psi(baseline, current)
    return DriftReport(
        baseline_rows=baseline_rows,
        current_rows=current_rows,
        min_rows=settings.drift_min_rows,
        psi=round(psi, 4),
        verdict=verdict_for(psi),
        categories=shares,
    )


# --- Walk 133: INPUT drift — embedding centroids, self-calibrated -------------
#
# PSI above watches the OUTPUT side (what the model said). This watches the
# INPUT side: the narrations themselves, via the embeddings we already store
# (zero quota — pure read). A new upstream format, a new customer segment, a
# merchant-name convention change: all of it moves the centroid (mean vector)
# of recent inputs away from the baseline's.
#
# THE THRESHOLD PROBLEM, solved honestly: every vendor doc admits the centroid-
# distance threshold "requires tuning for your corpus" — i.e. it's a magic
# number. Instead of inventing one, the baseline calibrates ITSELF: split the
# baseline into per-day centroids, measure how far each day sits from the
# overall baseline centroid (the corpus's own day-to-day wobble, mean ± std),
# and judge today as a z-score against that wobble. z-thresholds (2 = moderate,
# 3 = major) are the standard-deviations reading, not a corpus constant.
#
# Honesty rules, same lineage: thin current window or fewer than
# INPUT_MIN_BASELINE_DAYS usable baseline days → verdict None. A baseline whose
# days show (near-)ZERO variance cannot self-calibrate (z would divide by ~0 —
# in practice: constant mock vectors, or one identical batch replayed daily) →
# distance reported, z and verdict None, never a fake "major".

INPUT_Z_MODERATE = 2.0
INPUT_Z_MAJOR = 3.0
INPUT_MIN_BASELINE_DAYS = 3
INPUT_MIN_DAY_ROWS = 5
_STD_FLOOR = 1e-9


@dataclass(frozen=True)
class InputDriftReport:
    current_rows: int
    baseline_days_used: int
    min_rows: int
    centroid_distance: float | None   # 1 − cosine(current centroid, baseline centroid)
    baseline_mean_distance: float | None
    baseline_std_distance: float | None
    z_score: float | None
    verdict: str | None  # None = insufficient evidence OR uncalibratable


def compute_centroid(vectors: list[list[float]]) -> list[float] | None:
    if not vectors:
        return None
    dims = len(vectors[0])
    acc = [0.0] * dims
    for v in vectors:
        for i in range(dims):
            acc[i] += v[i]
    n = len(vectors)
    return [x / n for x in acc]


def centroid_distance(a: list[float], b: list[float]) -> float:
    from narration_enrichment.rag import cosine_similarity

    return 1.0 - cosine_similarity(a, b)


def input_verdict_for(z: float) -> str:
    if z >= INPUT_Z_MAJOR:
        return VERDICT_MAJOR
    if z >= INPUT_Z_MODERATE:
        return VERDICT_MODERATE
    return VERDICT_STABLE  # includes negative z — closer than usual is not drift


def build_input_report(db: Session, now: datetime | None = None) -> InputDriftReport:
    settings = get_settings()
    now = now or datetime.now(timezone.utc)
    current_start = now - timedelta(days=1)

    current_vecs = get_embeddings_between(db, current_start, now)

    day_centroids: list[list[float]] = []
    baseline_vecs: list[list[float]] = []
    for d in range(1, settings.drift_baseline_days + 1):
        day_end = current_start - timedelta(days=d - 1)
        day_vecs = get_embeddings_between(db, day_end - timedelta(days=1), day_end)
        if len(day_vecs) >= INPUT_MIN_DAY_ROWS:
            day_centroids.append(compute_centroid(day_vecs))  # type: ignore[arg-type]
            baseline_vecs.extend(day_vecs)

    if len(current_vecs) < settings.drift_min_rows or len(day_centroids) < INPUT_MIN_BASELINE_DAYS:
        return InputDriftReport(
            current_rows=len(current_vecs), baseline_days_used=len(day_centroids),
            min_rows=settings.drift_min_rows, centroid_distance=None,
            baseline_mean_distance=None, baseline_std_distance=None,
            z_score=None, verdict=None,
        )

    baseline_centroid = compute_centroid(baseline_vecs)
    distances = [centroid_distance(c, baseline_centroid) for c in day_centroids]
    mean_d = sum(distances) / len(distances)
    std_d = math.sqrt(sum((x - mean_d) ** 2 for x in distances) / len(distances))
    current_d = centroid_distance(compute_centroid(current_vecs), baseline_centroid)

    if std_d < _STD_FLOOR:
        # The corpus's own wobble is ~zero — nothing to calibrate against.
        return InputDriftReport(
            current_rows=len(current_vecs), baseline_days_used=len(day_centroids),
            min_rows=settings.drift_min_rows, centroid_distance=round(current_d, 6),
            baseline_mean_distance=round(mean_d, 6), baseline_std_distance=0.0,
            z_score=None, verdict=None,
        )

    z = (current_d - mean_d) / std_d
    return InputDriftReport(
        current_rows=len(current_vecs), baseline_days_used=len(day_centroids),
        min_rows=settings.drift_min_rows, centroid_distance=round(current_d, 6),
        baseline_mean_distance=round(mean_d, 6), baseline_std_distance=round(std_d, 6),
        z_score=round(z, 3), verdict=input_verdict_for(z),
    )

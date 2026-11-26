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
from narration_enrichment.db import get_category_counts_between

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

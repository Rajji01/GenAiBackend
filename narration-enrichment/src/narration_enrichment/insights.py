"""
Recurring-payee / subscription insight — a business feature (§3-14 owner-walk).

The question a transaction-enrichment product gets the moment it holds a few
months of a customer's statement: "which of these payees are RECURRING — the
rent, the salary credit, the SIP, the Netflix — so we can surface
subscriptions, forecast cash-flow, and flag a recurring charge that suddenly
STOPPED (a churned subscription) or a NEW one that just appeared?"

This answers it with ZERO new schema and ZERO LLM spend. It reads the
enrichment rows the pipeline already persisted (`merchant` + `created_at`),
groups by merchant in the database (db.get_recurring_merchants), and derives a
recurrence signal from the COUNT and the TIME SPAN. Pure read path: no write,
no provider call, no rate-limiter slot — so it is cheap, always-available, and
can't fail the way the generative path can.

Why frequency/cadence and NOT amount: this table has no amount column, by
design — "no tool sums money" is a standing rule on this platform (P5). So the
honest signal here is "how often, how regularly", never "how much". Naming that
limit is the point, not a gap to paper over.

Honest limits (rule 3-6 — flagged, not hidden):
- Cadence is the MEAN interval: span / (occurrences - 1). True periodicity
  needs the per-occurrence gap vector and its variance — a merchant hit on
  days 1, 2, 3, 90 has the same mean as one hit cleanly every ~30 days. So
  `likely_subscription` is a HINT (mean cadence lands in a weekly/fortnightly/
  monthly band), not a claim. A production version computes the gap vector +
  its coefficient of variation and gates on low variance.
- Merchant identity is the enrichment's `merchant` string as-is. Two spellings
  of one payee ("Swiggy" vs "SWIGGY Ltd") read as two merchants — merchant
  normalization is its own backlog item, deliberately not bundled here.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from narration_enrichment import db as db_module

# The smallest count we are willing to call "recurring" at all — two hits is a
# coincidence, three is a pattern. Callers may raise min_occurrences, but the
# subscription HINT never fires below this floor regardless.
DEFAULT_MIN_OCCURRENCES = 3

# Mean-interval bands (in days) that READ as a regular schedule: weekly,
# fortnightly, monthly — each with a tolerance window for real-world drift
# (a "monthly" charge lands anywhere from day 28 to day 32).
_CADENCE_BANDS = ((6.0, 8.0), (12.0, 16.0), (27.0, 32.0))

_SECONDS_PER_DAY = 86_400.0


def _as_aware(value: datetime) -> datetime:
    # SQLite hands datetimes back naive; treat them as the UTC they were
    # written as (every created_at default is datetime.now(timezone.utc)).
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _looks_periodic(avg_interval_days: float | None) -> bool:
    if avg_interval_days is None:
        return False
    return any(low <= avg_interval_days <= high for low, high in _CADENCE_BANDS)


def recurring_merchants(
    db: Session,
    *,
    min_occurrences: int = DEFAULT_MIN_OCCURRENCES,
    window_days: int | None = None,
) -> list[dict]:
    """Recurring payees, richest signal first (most-recently-active on top).

    `min_occurrences` — the recurrence floor (clamped to >= 2; one sighting
    is never "recurring"). `window_days` — restrict to rows created within
    the last N days (None = all history). Returns plain dicts the API layer
    maps to RecurringMerchant; keeping the shaping here (not in the route)
    lets the tests target the signal directly without HTTP.
    """
    min_occurrences = max(2, min_occurrences)
    since: datetime | None = None
    if window_days is not None:
        since = datetime.now(timezone.utc) - timedelta(days=window_days)

    rows = db_module.get_recurring_merchants(db, min_count=min_occurrences, since=since)

    insights: list[dict] = []
    for merchant, occurrences, first_seen, last_seen, categories_csv in rows:
        first_seen = _as_aware(first_seen)
        last_seen = _as_aware(last_seen)
        span_days = max(0.0, (last_seen - first_seen).total_seconds() / _SECONDS_PER_DAY)
        # Mean gap between consecutive sightings. None for a single sighting
        # (can't happen under min_occurrences>=2, but the guard keeps the
        # arithmetic honest if the floor ever changes).
        avg_interval_days = span_days / (occurrences - 1) if occurrences > 1 else None
        categories = sorted({c for c in (categories_csv or "").split(",") if c})

        insights.append(
            {
                "merchant": merchant,
                "occurrences": occurrences,
                "first_seen": first_seen,
                "last_seen": last_seen,
                "span_days": round(span_days, 2),
                "avg_interval_days": (
                    round(avg_interval_days, 2) if avg_interval_days is not None else None
                ),
                "categories": categories,
                # The soft hint: enough sightings AND a mean cadence that lands
                # in a human-schedule band. Deliberately conservative — a false
                # "subscription" label is worse than a missed one here.
                "likely_subscription": (
                    occurrences >= DEFAULT_MIN_OCCURRENCES
                    and _looks_periodic(avg_interval_days)
                ),
            }
        )
    return insights

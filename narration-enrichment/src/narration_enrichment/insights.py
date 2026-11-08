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
from narration_enrichment import merchant_norm

# The smallest count we are willing to call "recurring" at all — two hits is a
# coincidence, three is a pattern. Callers may raise min_occurrences, but the
# subscription HINT never fires below this floor regardless.
DEFAULT_MIN_OCCURRENCES = 3

# Mean-interval bands (in days) that READ as a regular schedule: weekly,
# fortnightly, monthly — each with a tolerance window for real-world drift
# (a "monthly" charge lands anywhere from day 28 to day 32).
_CADENCE_BANDS = ((6.0, 8.0), (12.0, 16.0), (27.0, 32.0))

# Walk 6 (stopped-recurring): the widest cadence we're willing to judge
# "stopped" against. Beyond ~45 days between sightings, the signal is too
# sparse to call a gap meaningful on any reasonable timescale — a quarterly
# payee that's 60 days quiet is NORMAL, not churned.
MAX_JUDGEABLE_CADENCE_DAYS = 45.0

# How many cadences of silence make a recurring payee "stopped". 2× is the
# conservative default: one missed cycle is noise (a late charge, a grace
# period); two full cycles of silence is a real signal.
DEFAULT_OVERDUE_FACTOR = 2.0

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

    # Walk 9 — fetch EVERY per-raw-string group (min_count=1) and merge by
    # canonical merchant key here. The recurrence floor is judged AFTER the
    # merge, deliberately: with HAVING >= N in SQL, "Swiggy" (2) and
    # "SWIGGY Ltd" (2) would both be dropped before they could unite into
    # the one 4-sighting payee they really are. The DB still does the heavy
    # lifting (rows -> groups); Python merges the few groups normalization
    # unites (groups ≤ distinct raw spellings, small by construction).
    rows = db_module.get_recurring_merchants(db, min_count=1, since=since)

    merged: dict[str, dict] = {}
    for merchant, occurrences, first_seen, last_seen, categories_csv in rows:
        key = merchant_norm.canonicalize(merchant)
        first_seen = _as_aware(first_seen)
        last_seen = _as_aware(last_seen)
        categories = {c for c in (categories_csv or "").split(",") if c}
        group = merged.get(key)
        if group is None:
            merged[key] = {
                "variants": {merchant: occurrences},
                "occurrences": occurrences,
                "first_seen": first_seen,
                "last_seen": last_seen,
                "categories": set(categories),
            }
        else:
            group["variants"][merchant] = group["variants"].get(merchant, 0) + occurrences
            group["occurrences"] += occurrences
            group["first_seen"] = min(group["first_seen"], first_seen)
            group["last_seen"] = max(group["last_seen"], last_seen)
            group["categories"] |= categories

    insights: list[dict] = []
    for key, group in merged.items():
        occurrences = group["occurrences"]
        if occurrences < min_occurrences:
            continue  # the floor, applied post-merge (see note above)
        first_seen, last_seen = group["first_seen"], group["last_seen"]
        span_days = max(0.0, (last_seen - first_seen).total_seconds() / _SECONDS_PER_DAY)
        # Mean gap between consecutive sightings. None for a single sighting
        # (can't happen under min_occurrences>=2, but the guard keeps the
        # arithmetic honest if the floor ever changes).
        avg_interval_days = span_days / (occurrences - 1) if occurrences > 1 else None

        insights.append(
            {
                # SHOW a real spelling the user has seen (most frequent raw
                # variant, deterministic tie-break) — the canonical key is
                # for GROUPING, exposed separately for API consumers.
                "merchant": merchant_norm.display_name(group["variants"]),
                "merchant_key": key,
                "occurrences": occurrences,
                "first_seen": first_seen,
                "last_seen": last_seen,
                "span_days": round(span_days, 2),
                "avg_interval_days": (
                    round(avg_interval_days, 2) if avg_interval_days is not None else None
                ),
                "categories": sorted(group["categories"]),
                # The soft hint: enough sightings AND a mean cadence that lands
                # in a human-schedule band. Deliberately conservative — a false
                # "subscription" label is worse than a missed one here.
                "likely_subscription": (
                    occurrences >= DEFAULT_MIN_OCCURRENCES
                    and _looks_periodic(avg_interval_days)
                ),
            }
        )
    # Same contract as before the merge: newest-active first.
    insights.sort(key=lambda m: m["last_seen"], reverse=True)
    return insights


def stopped_recurring(
    db: Session,
    *,
    min_occurrences: int = DEFAULT_MIN_OCCURRENCES,
    overdue_factor: float = DEFAULT_OVERDUE_FACTOR,
    now: datetime | None = None,
) -> list[dict]:
    """Walk 6 — recurring payees that have gone QUIET: the churned-subscription
    / failed-payment signal. "Your Netflix charge stopped — did you cancel, or
    did the payment fail?" is the proactive-alert version of Walk 5's view.

    A payee qualifies as "stopped" only under ALL of:
    - it was genuinely recurring (>= min_occurrences sightings, floored at 3 —
      calling a twice-seen merchant "churned" is noise),
    - its mean cadence is JUDGEABLE (> 0 and <= MAX_JUDGEABLE_CADENCE_DAYS —
      a quarterly payee can't be declared stopped after a month of silence),
    - the silence exceeds overdue_factor × its own cadence (default 2× — one
      missed cycle is a late charge; two is a signal).

    `now` is injectable so tests pin the arithmetic against a fixed clock;
    production callers leave it None (UTC now). Same honest limits as Walk 5
    (mean-not-variance cadence, raw-string merchant identity) — a payee that
    was always bursty can't be judged, and _judgeable filters most of those
    out via the cadence ceiling rather than pretending precision.
    """
    if now is None:
        now = datetime.now(timezone.utc)
    min_occurrences = max(3, min_occurrences)
    overdue_factor = max(1.0, overdue_factor)

    stopped: list[dict] = []
    for payee in recurring_merchants(db, min_occurrences=min_occurrences):
        cadence = payee["avg_interval_days"]
        if cadence is None or cadence <= 0 or cadence > MAX_JUDGEABLE_CADENCE_DAYS:
            continue  # not judgeable — sparse/burst cadence, stay silent
        days_since_last = max(
            0.0, (now - payee["last_seen"]).total_seconds() / _SECONDS_PER_DAY
        )
        overdue_ratio = days_since_last / cadence
        if overdue_ratio < overdue_factor:
            continue  # still inside its normal rhythm (or one late cycle)
        stopped.append(
            {
                "merchant": payee["merchant"],
                "merchant_key": payee["merchant_key"],
                "occurrences": payee["occurrences"],
                "last_seen": payee["last_seen"],
                "avg_interval_days": cadence,
                "days_since_last": round(days_since_last, 2),
                # "3.0" reads as: three of its own cycles have passed in
                # silence. The ratio IS the severity — sort key for a feed.
                "overdue_ratio": round(overdue_ratio, 2),
                "categories": payee["categories"],
                "was_likely_subscription": payee["likely_subscription"],
            }
        )
    # Most-overdue first — the feed order a notification system would use.
    stopped.sort(key=lambda s: s["overdue_ratio"], reverse=True)
    return stopped

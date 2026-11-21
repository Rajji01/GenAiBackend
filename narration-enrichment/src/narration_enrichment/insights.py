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


def duplicate_charges(
    db: Session,
    *,
    window_hours: float = 48.0,
    min_cadence_days: float = 7.0,
    window_days: int | None = None,
) -> list[dict]:
    """Walk 32 — the duplicate-charge signal (§3-14 ownership clause's own
    example). "Same payee charged TWICE within hours, when its own rhythm is
    weeks" — the thing a user wants flagged before they notice it on the
    statement.

    Honest scope (no amount column, by design — "no tool sums money"): this is
    a RHYTHM-BREAK signal, not a confirmed duplicate. Two Swiggy orders in one
    evening are normal; two rent-like monthly charges 3 hours apart are not.
    So it only fires when ALL hold:
    - the payee has >= 3 sightings (a rhythm exists to break),
    - its mean cadence >= min_cadence_days (fast-repeat merchants — food,
      cabs — are structurally exempt; rapid repeats ARE their rhythm),
    - a consecutive pair of sightings landed <= window_hours apart.

    One signal per payee (the TIGHTEST pair), `rapid_pairs` counts the rest —
    a feed, not a dump. `rhythm_break_ratio` = usual cadence ÷ observed gap
    (in the same unit): 56.0 reads "this gap is 56× tighter than this payee's
    normal rhythm" — the severity/sort key, same shape as overdue_ratio.

    Known softness (flagged): the duplicate pair itself drags the MEAN cadence
    down (a monthly payee with one duplicate reads ~20d on 4 sightings) — fine
    at the 7d floor, but a variance-aware cadence (walk-5's flagged next build)
    would firm this up too.
    """
    window_hours = max(0.1, window_hours)
    min_cadence_days = max(1.0, min_cadence_days)
    since: datetime | None = None
    if window_days is not None:
        since = datetime.now(timezone.utc) - timedelta(days=window_days)

    # Group the raw timeline by canonical key (walk-9 identity), tracking raw
    # spellings for display_name — same merge discipline as recurring_merchants.
    timelines: dict[str, dict] = {}
    for merchant, created_at in db_module.get_merchant_sightings(db, since=since):
        key = merchant_norm.canonicalize(merchant)
        group = timelines.setdefault(key, {"variants": {}, "times": []})
        group["variants"][merchant] = group["variants"].get(merchant, 0) + 1
        group["times"].append(_as_aware(created_at))

    signals: list[dict] = []
    for key, group in timelines.items():
        times = sorted(group["times"])
        n = len(times)
        if n < 3:
            continue  # no rhythm to break
        span_days = (times[-1] - times[0]).total_seconds() / _SECONDS_PER_DAY
        cadence_days = span_days / (n - 1)
        if cadence_days < min_cadence_days:
            continue  # fast-repeat payee — rapid pairs are its normal
        tightest: tuple[datetime, datetime, float] | None = None
        rapid_pairs = 0
        for earlier, later in zip(times, times[1:]):
            gap_hours = (later - earlier).total_seconds() / 3600.0
            if gap_hours <= window_hours:
                rapid_pairs += 1
                if tightest is None or gap_hours < tightest[2]:
                    tightest = (earlier, later, gap_hours)
        if tightest is None:
            continue
        first_at, second_at, gap_hours = tightest
        gap_days = max(gap_hours / 24.0, 1e-6)  # floor: a 0-gap pair stays finite
        signals.append(
            {
                "merchant": merchant_norm.display_name(group["variants"]),
                "merchant_key": key,
                "occurrences": n,
                "usual_interval_days": round(cadence_days, 2),
                "first_at": first_at,
                "second_at": second_at,
                "gap_hours": round(gap_hours, 2),
                "rapid_pairs": rapid_pairs,
                "rhythm_break_ratio": round(cadence_days / gap_days, 1),
            }
        )
    # Sharpest rhythm-break first — the feed order an alert system would use.
    signals.sort(key=lambda s: s["rhythm_break_ratio"], reverse=True)
    return signals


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


def new_merchants(
    db: Session,
    *,
    window_days: float = 7.0,
    now: datetime | None = None,
) -> dict:
    """Walk 44 — the NEW-PAYEE alert (insights family #4). "Money just went to
    a payee you've NEVER paid before" — the standard bank-app fraud-adjacent
    nudge, and the natural sibling of walk-6's stopped feed (one watches
    payees leaving, this watches payees arriving).

    A payee is "new" when its CANONICAL identity's first sighting falls inside
    the window. Canonical, deliberately: an old payee showing up under a new
    SPELLING ("SWIGGY Ltd" after months of "Swiggy") is NOT a new payee — a
    raw-string version of this feature would spam exactly the users with the
    messiest statements (test-pinned).

    The day-one guard: on a freshly-seeded account EVERY payee's first
    sighting is recent, and "all 40 of your payees are new!" is noise, not
    signal. So the feed fires only when history OLDER than the window exists
    (`history_before_window`); until then it returns an honest empty feed
    with the flag false — the caller can render "still learning your payees".

    Same contract as the rest of the family: pure read, zero LLM, zero new
    schema, canonical identity, newest-first feed. No amount column = this
    cannot and does not claim "suspicious AMOUNT", only "unprecedented payee".
    """
    window_days = max(0.1, window_days)
    current = _as_aware(now) if now is not None else datetime.now(timezone.utc)
    cutoff = current - timedelta(days=window_days)

    # Full history on purpose — "first ever" is unknowable from a windowed
    # slice. Same two-column projection as the duplicates walk.
    timelines: dict[str, dict] = {}
    for merchant, created_at in db_module.get_merchant_sightings(db):
        key = merchant_norm.canonicalize(merchant)
        group = timelines.setdefault(key, {"variants": {}, "times": []})
        group["variants"][merchant] = group["variants"].get(merchant, 0) + 1
        group["times"].append(_as_aware(created_at))

    history_before_window = any(
        min(group["times"]) < cutoff for group in timelines.values()
    )
    if not history_before_window:
        return {"history_before_window": False, "signals": []}

    signals: list[dict] = []
    for key, group in timelines.items():
        first_seen = min(group["times"])
        if first_seen < cutoff:
            continue  # known payee — possibly under a new spelling; not news
        signals.append(
            {
                "merchant": merchant_norm.display_name(group["variants"]),
                "merchant_key": key,
                "first_seen": first_seen,
                "occurrences": len(group["times"]),
                "days_ago": round((current - first_seen).total_seconds() / _SECONDS_PER_DAY, 1),
            }
        )
    # Newest arrival first — the feed order a notification system would use.
    signals.sort(key=lambda s: s["first_seen"], reverse=True)
    return {"history_before_window": True, "signals": signals}


def digest(db: Session, *, per_section: int = 5, now: datetime | None = None) -> dict:
    """Walk 54 — the family capstone: ONE call for a home-screen digest.

    Pure COMPOSITION, zero new signal logic (§3-7's positive case: the
    endpoint earns its existence because a UI home screen otherwise makes
    FOUR auth'd round-trips and can get four slightly-inconsistent
    snapshots; composing server-side gives one trip, one read, one moment).
    Each section is CAPPED (a digest is a teaser, not a dump — every feed
    keeps its own endpoint for the full list) and every section keeps its
    source feed's ORDER (that order is the signal's severity ranking) and
    its honesty flags (the new-payee day-one guard rides along — a digest
    must not launder a guarded-empty feed into a confident-empty one).
    """
    per_section = max(1, min(per_section, 20))
    recurring = recurring_merchants(db)
    stopped = stopped_recurring(db, now=now)
    dupes = duplicate_charges(db)
    new = new_merchants(db, now=now)
    return {
        "per_section": per_section,
        "recurring_total": len(recurring),
        "recurring": recurring[:per_section],
        "stopped_total": len(stopped),
        "stopped": stopped[:per_section],
        "duplicates_total": len(dupes),
        "duplicates": dupes[:per_section],
        "new_history_before_window": new["history_before_window"],
        "new_total": len(new["signals"]),
        "new": new["signals"][:per_section],
    }

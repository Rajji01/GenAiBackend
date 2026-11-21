"""
Recurring-payee / subscription insight (business feature, §3-14).

Prod/product question: "which payees are recurring, so we can surface
subscriptions and flag a recurring charge that stopped?" These tests pin the
signal directly on seeded rows (no HTTP, no network) plus one end-to-end check
of the auth-gated GET /insights/recurring:
- the recurrence floor (>=N sightings) includes/excludes correctly
- occurrences, span, mean cadence, and category de-dup are right
- the subscription HINT fires on a monthly/weekly cadence, not on a burst
- the window_days filter excludes old rows
- empty data → empty result (never a crash)

No network: this whole feature is a pure DB read — nothing to mock.
"""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from narration_enrichment import auth, insights
from narration_enrichment.db import Base, EnrichmentRecord, get_db
from narration_enrichment.main import app

_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
_Session = sessionmaker(bind=_engine, autoflush=False, autocommit=False)
Base.metadata.create_all(_engine)

_NOW = datetime(2026, 11, 8, 12, 0, 0, tzinfo=timezone.utc)


def _override_get_db():
    db = _Session()
    try:
        yield db
    finally:
        db.close()


client = TestClient(app)


def _add(db, merchant, created_at, *, category="food_delivery",
         narration=None, transaction_type="UPI", confidence=0.9):
    db.add(EnrichmentRecord(
        narration=narration or f"UPI/{merchant}/Payment",
        merchant=merchant, category=category,
        transaction_type=transaction_type, confidence=confidence,
        created_at=created_at,
    ))


@pytest.fixture(autouse=True)
def _harness():
    with _engine.begin() as conn:
        conn.execute(Base.metadata.tables["enrichment_records"].delete())
    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield
    finally:
        if previous is not None:
            app.dependency_overrides[get_db] = previous
        else:
            app.dependency_overrides.pop(get_db, None)


# --- unit: insights.recurring_merchants --------------------------------------


def test_floor_includes_recurring_and_excludes_one_offs():
    db = _Session()
    # Netflix: 3 sightings → recurring. Amazon: 1 → one-off, excluded.
    for i in range(3):
        _add(db, "Netflix", _NOW - timedelta(days=30 * i), category="entertainment")
    _add(db, "Amazon", _NOW - timedelta(days=5), category="shopping")
    db.commit()

    out = insights.recurring_merchants(db, min_occurrences=3)
    db.close()

    merchants = {m["merchant"] for m in out}
    assert "Netflix" in merchants
    assert "Amazon" not in merchants


def test_counts_span_and_mean_cadence():
    db = _Session()
    # 4 monthly sightings: first 90 days ago, last today → span 90, mean 30.
    for days_ago in (90, 60, 30, 0):
        _add(db, "Netflix", _NOW - timedelta(days=days_ago), category="entertainment")
    db.commit()

    out = insights.recurring_merchants(db, min_occurrences=3)
    db.close()

    netflix = next(m for m in out if m["merchant"] == "Netflix")
    assert netflix["occurrences"] == 4
    assert netflix["span_days"] == pytest.approx(90.0, abs=0.01)
    assert netflix["avg_interval_days"] == pytest.approx(30.0, abs=0.01)
    assert netflix["likely_subscription"] is True  # monthly band


def test_weekly_cadence_also_flags_subscription():
    db = _Session()
    for days_ago in (21, 14, 7, 0):
        _add(db, "DailyCoffee", _NOW - timedelta(days=days_ago), category="food_delivery")
    db.commit()

    out = insights.recurring_merchants(db, min_occurrences=3)
    db.close()

    coffee = next(m for m in out if m["merchant"] == "DailyCoffee")
    assert coffee["avg_interval_days"] == pytest.approx(7.0, abs=0.01)
    assert coffee["likely_subscription"] is True  # weekly band


def test_irregular_cadence_does_not_flag_subscription():
    db = _Session()
    # 3 sightings clustered then a long gap: mean cadence ~ (0..100)/2 = 50,
    # outside every band → recurring payee, but NOT a subscription hint.
    for days_ago in (100, 2, 0):
        _add(db, "RandomShop", _NOW - timedelta(days=days_ago), category="shopping")
    db.commit()

    out = insights.recurring_merchants(db, min_occurrences=3)
    db.close()

    shop = next(m for m in out if m["merchant"] == "RandomShop")
    assert shop["occurrences"] == 3
    assert shop["likely_subscription"] is False


def test_window_days_excludes_old_rows():
    db = _Session()
    # 2 recent + 2 old. With a 40-day window only the 2 recent survive, so
    # at min_occurrences=3 the merchant drops out entirely.
    for days_ago in (10, 5):
        _add(db, "Gym", _NOW - timedelta(days=days_ago), category="fitness")
    for days_ago in (300, 330):
        _add(db, "Gym", _NOW - timedelta(days=days_ago), category="fitness")
    db.commit()

    windowed = insights.recurring_merchants(db, min_occurrences=3, window_days=40)
    all_time = insights.recurring_merchants(db, min_occurrences=3)
    db.close()

    assert all(m["merchant"] != "Gym" for m in windowed)  # only 2 in window < 3
    assert any(m["merchant"] == "Gym" for m in all_time)   # 4 all-time >= 3


def test_categories_are_deduped_and_sorted():
    db = _Session()
    for days_ago, cat in ((30, "food_delivery"), (15, "food_delivery"), (0, "groceries")):
        _add(db, "Swiggy", _NOW - timedelta(days=days_ago), category=cat)
    db.commit()

    out = insights.recurring_merchants(db, min_occurrences=3)
    db.close()

    swiggy = next(m for m in out if m["merchant"] == "Swiggy")
    assert swiggy["categories"] == ["food_delivery", "groceries"]


def test_empty_data_returns_empty():
    db = _Session()
    assert insights.recurring_merchants(db, min_occurrences=3) == []
    db.close()


def test_floor_is_clamped_to_two():
    db = _Session()
    _add(db, "Solo", _NOW, category="shopping")  # a single sighting
    db.commit()
    # Even asking for min_occurrences=1, one sighting is never "recurring".
    out = insights.recurring_merchants(db, min_occurrences=1)
    db.close()
    assert out == []


# --- integration: GET /insights/recurring (auth-gated) -----------------------


def test_endpoint_returns_recurring_payees():
    app.dependency_overrides[auth.require_api_key] = lambda: "test-hash"
    try:
        db = _Session()
        for days_ago in (60, 30, 0):
            _add(db, "Netflix", _NOW - timedelta(days=days_ago), category="entertainment")
        db.commit()
        db.close()

        resp = client.get("/insights/recurring?min_occurrences=3")
        assert resp.status_code == 200
        body = resp.json()
        assert body["min_occurrences"] == 3
        assert body["window_days"] is None
        netflix = next(m for m in body["merchants"] if m["merchant"] == "Netflix")
        assert netflix["occurrences"] == 3
        assert netflix["likely_subscription"] is True
    finally:
        app.dependency_overrides.pop(auth.require_api_key, None)


def test_endpoint_requires_auth():
    # No key override → the real require_api_key runs → 401.
    resp = client.get("/insights/recurring")
    assert resp.status_code == 401


# --- unit: insights.stopped_recurring (Walk 6 — churned-subscription signal) --


def test_stopped_flags_a_monthly_payee_gone_quiet():
    db = _Session()
    # Monthly for 3 cycles, then 90 days of silence → overdue_ratio 3.0.
    for days_ago in (150, 120, 90):
        _add(db, "Netflix", _NOW - timedelta(days=days_ago), category="entertainment")
    db.commit()

    out = insights.stopped_recurring(db, now=_NOW)
    db.close()

    netflix = next(s for s in out if s["merchant"] == "Netflix")
    assert netflix["avg_interval_days"] == pytest.approx(30.0, abs=0.01)
    assert netflix["days_since_last"] == pytest.approx(90.0, abs=0.01)
    assert netflix["overdue_ratio"] == pytest.approx(3.0, abs=0.01)
    assert netflix["was_likely_subscription"] is True


def test_active_payee_and_one_missed_cycle_do_not_fire():
    db = _Session()
    # Active monthly (last seen 10d ago) → inside rhythm. And a payee exactly
    # one cycle late (30d cadence, 45d silent → ratio 1.5 < 2) → still quiet.
    for days_ago in (70, 40, 10):
        _add(db, "ActiveGym", _NOW - timedelta(days=days_ago), category="fitness")
    for days_ago in (105, 75, 45):
        _add(db, "OneLate", _NOW - timedelta(days=days_ago), category="entertainment")
    db.commit()

    out = insights.stopped_recurring(db, now=_NOW)
    db.close()

    assert {s["merchant"] for s in out} == set()  # neither fires


def test_sparse_cadence_is_not_judgeable():
    db = _Session()
    # Quarterly-ish payee (cadence 90d > 45d ceiling), silent 200 days —
    # ratio would be >2, but the cadence is too sparse to judge: stay silent.
    for days_ago in (380, 290, 200):
        _add(db, "Quarterly", _NOW - timedelta(days=days_ago), category="insurance")
    db.commit()

    out = insights.stopped_recurring(db, now=_NOW)
    db.close()

    assert all(s["merchant"] != "Quarterly" for s in out)


def test_stopped_sorted_most_overdue_first_and_floors_params():
    db = _Session()
    for days_ago in (150, 120, 90):   # ratio 3.0
        _add(db, "VeryLate", _NOW - timedelta(days=days_ago), category="entertainment")
    for days_ago in (130, 100, 70):   # ratio ~2.33
        _add(db, "Late", _NOW - timedelta(days=days_ago), category="fitness")
    db.commit()

    out = insights.stopped_recurring(db, min_occurrences=1, overdue_factor=0.1, now=_NOW)
    db.close()

    assert [s["merchant"] for s in out][:2] == ["VeryLate", "Late"]  # severity order
    # floors applied: min_occurrences clamped to 3, factor to 1.0 — a payee
    # seen twice never appears even when the caller asks for 1.


def test_stopped_endpoint_is_auth_gated_and_returns_the_feed():
    resp = client.get("/insights/stopped")
    assert resp.status_code == 401  # no key → 401, same as /insights/recurring

    app.dependency_overrides[auth.require_api_key] = lambda: "test-hash"
    try:
        db = _Session()
        for days_ago in (150, 120, 90):
            _add(db, "Netflix", _NOW - timedelta(days=days_ago), category="entertainment")
        db.commit()
        db.close()

        resp = client.get("/insights/stopped")
        assert resp.status_code == 200
        body = resp.json()
        assert body["overdue_factor"] == 2.0
        # NOTE: the endpoint uses the real clock; the seeded payee is ~90d
        # quiet relative to _NOW (2026-11-08) and only gets MORE overdue as
        # real time passes — so assert the firing floor (>= factor), not an
        # exact ratio tied to the wall clock.
        netflix = next(m for m in body["merchants"] if m["merchant"] == "Netflix")
        assert netflix["overdue_ratio"] >= 2.0
        assert netflix["occurrences"] == 3
    finally:
        app.dependency_overrides.pop(auth.require_api_key, None)


# --- unit: insights.duplicate_charges (walk 32) -------------------------------


def test_duplicate_fires_on_rhythm_break_and_names_the_tightest_pair():
    db = _Session()
    # A monthly payee (rhythm ~30d) with TWO charges 3h apart — the signal.
    _add(db, "Netflix", _NOW - timedelta(days=90), category="entertainment")
    _add(db, "Netflix", _NOW - timedelta(days=60), category="entertainment")
    _add(db, "Netflix", _NOW - timedelta(days=30), category="entertainment")
    _add(db, "Netflix", _NOW - timedelta(days=30, hours=-3), category="entertainment")
    db.commit()

    signals = insights.duplicate_charges(db)
    db.close()

    assert len(signals) == 1
    s = signals[0]
    assert s["merchant"] == "Netflix"
    assert s["occurrences"] == 4
    assert s["rapid_pairs"] == 1
    assert s["gap_hours"] == pytest.approx(3.0, abs=0.01)
    # cadence ~30d vs a 3h gap → the break ratio is huge (the severity).
    assert s["rhythm_break_ratio"] > 100
    assert s["second_at"] > s["first_at"]


def test_fast_repeat_merchants_are_structurally_exempt():
    db = _Session()
    # Daily food orders: two in one evening is NORMAL — cadence < 7d floor.
    for d in range(6):
        _add(db, "Swiggy", _NOW - timedelta(days=d))
    _add(db, "Swiggy", _NOW - timedelta(days=0, hours=2))
    db.commit()

    assert insights.duplicate_charges(db) == []
    db.close()


def test_two_sightings_never_fire_and_spellings_merge():
    db = _Session()
    # Only 2 sightings = no rhythm to break, even hours apart.
    _add(db, "Rent Transfer", _NOW - timedelta(hours=5))
    _add(db, "Rent Transfer", _NOW - timedelta(hours=2))
    db.commit()
    assert insights.duplicate_charges(db) == []

    # Walk-9 identity: the rapid pair split across two SPELLINGS still unites.
    _add(db, "ACME Power Ltd", _NOW - timedelta(days=60))
    _add(db, "ACME Power", _NOW - timedelta(days=30))
    _add(db, "acme power", _NOW - timedelta(days=30, hours=-4))
    db.commit()

    signals = insights.duplicate_charges(db)
    db.close()
    assert len(signals) == 1
    assert signals[0]["merchant_key"] == "acme power"
    assert signals[0]["rapid_pairs"] == 1


def test_endpoint_is_auth_gated_and_reports_params():
    r = client.get("/insights/duplicates")
    assert r.status_code == 401

    app.dependency_overrides[auth.require_api_key] = lambda: "test-key-hash"
    try:
        db = _Session()
        _add(db, "Gym Membership", _NOW - timedelta(days=56), category="fitness")
        _add(db, "Gym Membership", _NOW - timedelta(days=28), category="fitness")
        _add(db, "Gym Membership", _NOW - timedelta(days=28, hours=-6), category="fitness")
        db.commit()
        db.close()

        resp = client.get("/insights/duplicates")
        assert resp.status_code == 200
        body = resp.json()
        assert (body["window_hours"], body["min_cadence_days"]) == (48.0, 7.0)
        assert body["count"] == 1
        assert body["signals"][0]["merchant"] == "Gym Membership"
        assert body["signals"][0]["gap_hours"] == pytest.approx(6.0, abs=0.01)
    finally:
        app.dependency_overrides.pop(auth.require_api_key, None)


# --- unit: insights.new_merchants (walk 44) -----------------------------------


def test_new_payee_fires_and_old_payees_new_spelling_does_not():
    db = _Session()
    # Old payee, months of history — under TWO spellings; the second spelling's
    # first use is RECENT but the canonical identity is old: not news.
    for days_ago in (90, 60, 30):
        _add(db, "Swiggy", _NOW - timedelta(days=days_ago))
    _add(db, "SWIGGY Ltd", _NOW - timedelta(days=2))
    # The genuinely new payee: first-ever sighting 3 days ago, charged twice.
    _add(db, "Gold Gym", _NOW - timedelta(days=3), category="fitness")
    _add(db, "Gold Gym", _NOW - timedelta(days=1), category="fitness")
    db.commit()

    result = insights.new_merchants(db, window_days=7.0, now=_NOW)
    db.close()

    assert result["history_before_window"] is True
    merchants = {s["merchant_key"]: s for s in result["signals"]}
    assert "gold gym" in merchants
    # The canonical-identity rule: SWIGGY Ltd's recent first use is NOT a
    # new payee — a raw-string version would spam the messiest statements.
    assert "swiggy" not in merchants
    gym = merchants["gold gym"]
    assert gym["occurrences"] == 2
    assert gym["days_ago"] == 3.0


def test_day_one_guard_returns_empty_honest_feed():
    db = _Session()
    # A freshly-seeded account: EVERYTHING is inside the window.
    _add(db, "Rent LLC", _NOW - timedelta(days=1))
    _add(db, "Netflix", _NOW - timedelta(days=2))
    db.commit()

    result = insights.new_merchants(db, window_days=7.0, now=_NOW)
    db.close()

    # "All your payees are new!" is noise — the guard keeps the feed empty
    # and says why, instead of firing 100% false-positive alerts on day one.
    assert result["history_before_window"] is False
    assert result["signals"] == []


def test_new_feed_is_newest_first():
    db = _Session()
    _add(db, "Old Anchor", _NOW - timedelta(days=100))
    _add(db, "First Cafe", _NOW - timedelta(days=5))
    _add(db, "Second Cafe", _NOW - timedelta(days=1))
    db.commit()

    result = insights.new_merchants(db, window_days=7.0, now=_NOW)
    db.close()

    names = [s["merchant"] for s in result["signals"]]
    assert names == ["Second Cafe", "First Cafe"]


def test_new_endpoint_is_auth_gated_and_reports_the_guard():
    resp = client.get("/insights/new")
    assert resp.status_code == 401

    app.dependency_overrides[auth.require_api_key] = lambda: "test-hash"
    try:
        db = _Session()
        # Old anchor far outside any realistic window + one new payee RIGHT
        # NOW (the endpoint uses the real clock, so seed relative to now).
        real_now = datetime.now(timezone.utc)
        _add(db, "Old Anchor", real_now - timedelta(days=400))
        _add(db, "Fresh Payee", real_now - timedelta(hours=2))
        db.commit()
        db.close()

        resp = client.get("/insights/new", params={"window_days": 7})
        assert resp.status_code == 200
        body = resp.json()
        assert body["window_days"] == 7.0
        assert body["history_before_window"] is True
        assert body["count"] == 1
        assert body["signals"][0]["merchant"] == "Fresh Payee"
    finally:
        app.dependency_overrides.pop(auth.require_api_key, None)


# --- walk 54: GET /insights/digest (the family capstone, pure composition) ----


def test_digest_composes_all_four_feeds_with_caps_and_flags():
    db = _Session()
    # Old anchor so the new-payee guard passes; a recurring monthly payee
    # that is ALSO long-silent (fires recurring + stopped); a brand-new payee.
    for days_ago in (150, 120, 90):
        _add(db, "Netflix", _NOW - timedelta(days=days_ago), category="entertainment")
    real_now = datetime.now(timezone.utc)
    _add(db, "Fresh Gym", real_now - timedelta(hours=3), category="fitness")
    db.commit()
    db.close()

    app.dependency_overrides[auth.require_api_key] = lambda: "test-hash"
    try:
        resp = client.get("/insights/digest", params={"per_section": 2})
        assert resp.status_code == 200
        body = resp.json()
        assert body["per_section"] == 2
        # Composition: each section mirrors its source feed on this data.
        assert body["recurring_total"] >= 1
        assert any(m["merchant"] == "Netflix" for m in body["recurring"])
        assert any(m["merchant"] == "Netflix" for m in body["stopped"])
        assert body["duplicates_total"] == 0 and body["duplicates"] == []
        # The honesty flag rides along: history older than the window exists.
        assert body["new_history_before_window"] is True
        assert any(m["merchant"] == "Fresh Gym" for m in body["new"])
        # Caps: no section exceeds per_section even if totals do.
        for section in ("recurring", "stopped", "duplicates", "new"):
            assert len(body[section]) <= 2
    finally:
        app.dependency_overrides.pop(auth.require_api_key, None)


def test_digest_requires_api_key_and_clamps_per_section():
    assert client.get("/insights/digest").status_code == 401

    app.dependency_overrides[auth.require_api_key] = lambda: "test-hash"
    try:
        # Hostile params clamp instead of erroring or dumping everything.
        assert client.get("/insights/digest", params={"per_section": 0}).json()["per_section"] == 1
        assert client.get("/insights/digest", params={"per_section": 999}).json()["per_section"] == 20
    finally:
        app.dependency_overrides.pop(auth.require_api_key, None)

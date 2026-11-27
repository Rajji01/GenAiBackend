"""
Walk 41 — prediction-drift monitor: PSI over the category distribution.

The contract: identical distributions read ~0; a genuinely shifted mix
crosses the standard thresholds; a category seen in only one window is
a large-but-finite contribution (smoothing, no infinities); thin
windows yield verdict None — insufficient evidence, never fake-stable;
and the baseline window ends where the current one begins.
"""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from narration_enrichment import auth, drift
from narration_enrichment.db import Base, EnrichmentRecord, get_db, insert_api_key
from narration_enrichment.main import app


_test_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
_TestSessionLocal = sessionmaker(bind=_test_engine, autoflush=False, autocommit=False)
Base.metadata.create_all(_test_engine)


def _override_get_db():
    db = _TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


client = TestClient(app)
RAW_KEY = "drift-test-key"
NOW = datetime.now(timezone.utc)


@pytest.fixture(autouse=True)
def _harness():
    with _test_engine.begin() as conn:
        conn.execute(Base.metadata.tables["enrichment_records"].delete())
        conn.execute(Base.metadata.tables["api_keys"].delete())
    db = _TestSessionLocal()
    try:
        insert_api_key(db, key_hash=auth.hash_key(RAW_KEY), label="drift-tests")
    finally:
        db.close()
    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield
    finally:
        if previous is not None:
            app.dependency_overrides[get_db] = previous
        else:
            app.dependency_overrides.pop(get_db, None)


def _seed(category: str, count: int, *, days_ago: float):
    db = _TestSessionLocal()
    try:
        for i in range(count):
            db.add(EnrichmentRecord(
                narration=f"seed {category} {days_ago} {i}",
                merchant="M", category=category, transaction_type="upi",
                confidence=0.9,
                created_at=NOW - timedelta(days=days_ago),
            ))
        db.commit()
    finally:
        db.close()


# --- the pure metric --------------------------------------------------------------


def test_identical_distributions_read_near_zero():
    counts = {"food_delivery": 50, "shopping": 30, "other": 20}
    psi, _ = drift.compute_psi(counts, dict(counts))
    assert psi == pytest.approx(0.0, abs=1e-9)
    assert drift.verdict_for(psi) == "stable"


def test_a_real_shift_crosses_major():
    baseline = {"food_delivery": 80, "shopping": 20}
    current = {"food_delivery": 20, "shopping": 80}  # the mix inverted
    psi, shares = drift.compute_psi(baseline, current)
    assert psi >= drift.PSI_MAJOR
    assert drift.verdict_for(psi) == "major"
    # Largest mover first — the operator's first glance.
    assert shares[0].psi_contribution >= shares[-1].psi_contribution


def test_unseen_category_is_large_but_finite():
    # The failure mode smoothing exists for: ln(0) / division by zero.
    baseline = {"food_delivery": 100}
    current = {"food_delivery": 50, "salary": 50}  # brand-new category
    psi, _ = drift.compute_psi(baseline, current)
    assert psi != float("inf") and psi == psi  # finite, not NaN
    assert psi > 0


def test_verdict_thresholds_are_the_standard_ones():
    assert drift.verdict_for(0.05) == "stable"
    assert drift.verdict_for(0.10) == "moderate"
    assert drift.verdict_for(0.25) == "major"


# --- the windowed report -----------------------------------------------------------


def test_thin_windows_mean_none_not_fake_stable():
    _seed("food_delivery", 5, days_ago=0.5)   # current: 5 < min 20
    _seed("food_delivery", 100, days_ago=3)   # baseline: plenty
    db = _TestSessionLocal()
    try:
        report = drift.build_report(db, now=NOW)
    finally:
        db.close()
    assert report.psi is None
    assert report.verdict is None
    assert report.categories == []


def test_baseline_ends_where_current_begins():
    # A row 0.5 days old is CURRENT, 3 days old is BASELINE, and one
    # older than the baseline window (10 days) is in NEITHER.
    _seed("food_delivery", 30, days_ago=0.5)
    _seed("food_delivery", 30, days_ago=3)
    _seed("food_delivery", 99, days_ago=10)  # beyond 1 + 7 days: ignored
    db = _TestSessionLocal()
    try:
        report = drift.build_report(db, now=NOW)
    finally:
        db.close()
    assert report.current_rows == 30
    assert report.baseline_rows == 30
    assert report.verdict == "stable"


def test_ops_drift_route_rolls_it_up_and_is_auth_gated():
    assert client.get("/ops/drift").status_code == 401

    _seed("food_delivery", 40, days_ago=3)
    _seed("shopping", 10, days_ago=3)
    _seed("food_delivery", 10, days_ago=0.5)
    _seed("shopping", 40, days_ago=0.5)  # the mix flipped in a day
    r = client.get("/ops/drift", headers={"X-API-Key": RAW_KEY})
    assert r.status_code == 200
    body = r.json()
    assert body["verdict"] == "major"
    assert body["psi"] >= body["thresholds"]["major"]
    assert body["baseline_rows"] == 50 and body["current_rows"] == 50
    top = body["categories"][0]
    assert top["category"] in {"food_delivery", "shopping"}
    assert top["psi_contribution"] > 0

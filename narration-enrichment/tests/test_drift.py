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


def _seed_vecs(vectors, *, days_ago: float):
    """Walk 133 — rows WITH embeddings, for the input-drift half."""
    import json as _json

    db = _TestSessionLocal()
    try:
        for i, v in enumerate(vectors):
            db.add(EnrichmentRecord(
                narration=f"vec {days_ago} {i}",
                merchant="M", category="other", transaction_type="upi",
                confidence=0.9, embedding=_json.dumps(v),
                created_at=NOW - timedelta(days=days_ago),
            ))
        db.commit()
    finally:
        db.close()


def _day_batch(base, *, jitter: float, n: int, seed: int):
    """n vectors around `base` with deterministic per-day jitter, so day
    centroids wobble a LITTLE — the self-calibration needs real variance."""
    import random as _random

    rng = _random.Random(seed)
    return [[x + rng.uniform(-jitter, jitter) for x in base] for _ in range(n)]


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


# --- Walk 133: INPUT drift (embedding centroids, self-calibrated z-score) -----

BASE = [1.0, 0.2, -0.3]
SHIFTED = [-0.2, 1.0, 0.4]  # a genuinely different input neighborhood


def _seed_baseline_days(days: int = 4, jitter: float = 0.05):
    for d in range(1, days + 1):
        _seed_vecs(_day_batch(BASE, jitter=jitter, n=6, seed=d), days_ago=d + 0.5)


def test_input_drift_same_neighborhood_is_stable():
    _seed_baseline_days()
    _seed_vecs(_day_batch(BASE, jitter=0.05, n=20, seed=99), days_ago=0.5)

    db = _TestSessionLocal()
    report = drift.build_input_report(db, now=NOW)
    db.close()

    assert report.current_rows == 20 and report.baseline_days_used == 4
    assert report.verdict == "stable"
    assert report.z_score is not None  # calibrated, not dodged


def test_input_drift_shifted_neighborhood_is_major():
    _seed_baseline_days()
    _seed_vecs(_day_batch(SHIFTED, jitter=0.05, n=20, seed=99), days_ago=0.5)

    db = _TestSessionLocal()
    report = drift.build_input_report(db, now=NOW)
    db.close()

    # The centroid moved far outside the baseline's own day-to-day wobble.
    assert report.verdict == "major"
    assert report.z_score > drift.INPUT_Z_MAJOR
    assert report.centroid_distance > report.baseline_mean_distance


def test_input_drift_thin_windows_mean_none_not_stable():
    _seed_baseline_days(days=2)  # < INPUT_MIN_BASELINE_DAYS usable days
    _seed_vecs(_day_batch(BASE, jitter=0.05, n=20, seed=99), days_ago=0.5)

    db = _TestSessionLocal()
    report = drift.build_input_report(db, now=NOW)
    db.close()

    assert report.verdict is None and report.z_score is None


def test_input_drift_zero_variance_baseline_cannot_self_calibrate():
    # Every baseline day = the IDENTICAL constant vector (the mock-embedding
    # world): day centroids don't wobble at all -> std ~ 0 -> dividing would
    # manufacture a verdict. Distance still reported; z + verdict honestly None.
    for d in range(1, 5):
        _seed_vecs([list(BASE) for _ in range(6)], days_ago=d + 0.5)
    _seed_vecs([list(BASE) for _ in range(20)], days_ago=0.5)

    db = _TestSessionLocal()
    report = drift.build_input_report(db, now=NOW)
    db.close()

    assert report.baseline_std_distance == 0.0
    assert report.z_score is None and report.verdict is None
    assert report.centroid_distance is not None  # the fact, without the fake verdict


def test_ops_drift_input_endpoint_auth_and_shape():
    assert client.get("/ops/drift/input").status_code == 401

    _seed_baseline_days()
    _seed_vecs(_day_batch(BASE, jitter=0.05, n=20, seed=99), days_ago=0.5)
    body = client.get("/ops/drift/input", headers={"X-API-Key": RAW_KEY}).json()

    assert body["verdict"] == "stable"
    assert body["thresholds"] == {"z_moderate": 2.0, "z_major": 3.0}
    assert body["baseline_days_used"] == 4

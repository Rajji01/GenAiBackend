"""
Merchant normalization (Walk 9) — one payee, one identity.

Pins: the canonical key (case/punctuation/legal-suffix insensitive, with the
only-a-suffix fallback), the deterministic display name, and the insights
merge — two spellings of one payee unite into ONE recurring merchant, with
the recurrence floor judged AFTER the merge (the whole reason the floor
moved out of SQL HAVING). No network.
"""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from narration_enrichment import insights, merchant_norm
from narration_enrichment.db import Base, EnrichmentRecord

_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
_Session = sessionmaker(bind=_engine, autoflush=False, autocommit=False)
Base.metadata.create_all(_engine)

_NOW = datetime(2026, 11, 8, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _clean():
    with _engine.begin() as conn:
        conn.execute(Base.metadata.tables["enrichment_records"].delete())
    yield


def _add(db, merchant, days_ago, category="food_delivery"):
    db.add(EnrichmentRecord(
        narration=f"UPI/{merchant}/Payment", merchant=merchant, category=category,
        transaction_type="UPI", confidence=0.9,
        created_at=_NOW - timedelta(days=days_ago),
    ))


# --- unit: canonicalize / display_name ----------------------------------------


def test_case_punctuation_and_suffixes_collapse_to_one_key():
    assert merchant_norm.canonicalize("SWIGGY") == "swiggy"
    assert merchant_norm.canonicalize("Swiggy Ltd") == "swiggy"
    assert merchant_norm.canonicalize("  swiggy, LTD. ") == "swiggy"
    assert merchant_norm.canonicalize("Swiggy Pvt Ltd") == "swiggy"  # both stripped


def test_suffix_inside_a_name_survives_and_different_tokens_stay_apart():
    # "Co" mid-name is part of the name; only TRAILING furniture is stripped.
    assert merchant_norm.canonicalize("Coffee Co Roasters") == "coffee co roasters"
    # token-level normalization, NOT entity resolution — honest limit:
    assert merchant_norm.canonicalize("Netflix India") != merchant_norm.canonicalize("Netflix")


def test_only_a_suffix_falls_back_instead_of_emptying():
    # a merchant literally named "Co." must not get the empty key (which
    # would merge every such merchant into one phantom payee).
    assert merchant_norm.canonicalize("Co.") == "co"


def test_display_name_most_frequent_then_deterministic():
    assert merchant_norm.display_name({"Swiggy": 3, "SWIGGY Ltd": 1}) == "Swiggy"
    # tie → alphabetical, so the shown name never flips between responses
    assert merchant_norm.display_name({"B-Spelling": 2, "A-Spelling": 2}) == "A-Spelling"
    with pytest.raises(ValueError):
        merchant_norm.display_name({})


# --- integration: the insights merge ------------------------------------------


def test_two_spellings_merge_into_one_recurring_payee():
    db = _Session()
    # Each spelling alone is BELOW the floor (2 < 3); together they are one
    # 4-sighting monthly payee — the exact case raw-string grouping missed.
    _add(db, "Swiggy", 90); _add(db, "Swiggy", 30)
    _add(db, "SWIGGY Ltd", 60); _add(db, "SWIGGY Ltd", 0)
    db.commit()

    out = insights.recurring_merchants(db, min_occurrences=3)
    db.close()

    assert len(out) == 1
    payee = out[0]
    assert payee["merchant_key"] == "swiggy"
    assert payee["merchant"] in ("Swiggy", "SWIGGY Ltd")  # a REAL spelling, not the key
    assert payee["occurrences"] == 4
    assert payee["span_days"] == pytest.approx(90.0, abs=0.01)
    assert payee["avg_interval_days"] == pytest.approx(30.0, abs=0.01)
    assert payee["likely_subscription"] is True  # only visible once united


def test_distinct_payees_do_not_merge():
    db = _Session()
    for d in (60, 30, 0):
        _add(db, "Swiggy", d)
        _add(db, "Zomato", d, category="food_delivery")
    db.commit()
    out = insights.recurring_merchants(db, min_occurrences=3)
    db.close()
    assert {m["merchant_key"] for m in out} == {"swiggy", "zomato"}


def test_stopped_feed_carries_the_merged_identity():
    db = _Session()
    # merged monthly payee, quiet 90d → fires; key + display both present.
    _add(db, "Netflix", 150); _add(db, "NETFLIX Ltd", 120); _add(db, "Netflix", 90)
    db.commit()
    out = insights.stopped_recurring(db, now=_NOW)
    db.close()
    assert len(out) == 1
    assert out[0]["merchant_key"] == "netflix"
    assert out[0]["merchant"] == "Netflix"  # most frequent raw spelling
    assert out[0]["overdue_ratio"] == pytest.approx(3.0, abs=0.01)

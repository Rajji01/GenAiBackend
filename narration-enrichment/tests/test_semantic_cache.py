"""
Semantic response cache — the cost + latency lever on /enrich.

Prod-reality question (interview-prep/README.md, §3-12 Job A): "repeated /
near-identical inputs cost real money every time?" — a near-identical narration
we've already enriched returns its stored result with ZERO LLM spend. These
tests pin: a hit skips the generative call, a below-threshold query does NOT,
embed-outage and bad data degrade to a miss (never a 500), and the hit-rate
counters are honest.

No network: embed + the LLM are mocked; DB is in-memory SQLite.
"""

import json
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import narration_enrichment.main as main_module
from narration_enrichment import semantic_cache
from narration_enrichment.db import Base, EnrichmentRecord, get_db
from narration_enrichment.main import app
from narration_enrichment.models import TransactionEnrichment
from narration_enrichment.rate_limiter import RateLimiter

_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
_Session = sessionmaker(bind=_engine, autoflush=False, autocommit=False)
Base.metadata.create_all(_engine)


def _override_get_db():
    db = _Session()
    try:
        yield db
    finally:
        db.close()


client = TestClient(app)

SEED_VEC = [1.0, 0.0, 0.0]
ORTHOGONAL_VEC = [0.0, 1.0, 0.0]  # cosine 0 vs SEED_VEC → clear miss


def _seed(db, narration, embedding, merchant="Swiggy", category="food_delivery",
          transaction_type="UPI", confidence=0.91):
    db.add(EnrichmentRecord(
        narration=narration, merchant=merchant, category=category,
        transaction_type=transaction_type, confidence=confidence,
        embedding=json.dumps(embedding),
    ))
    db.commit()


@pytest.fixture(autouse=True)
def _harness(monkeypatch):
    # conftest defaults the cache OFF for the whole suite (constant mock
    # vectors false-hit it); THESE tests own their vectors, so turn it on.
    monkeypatch.setattr(semantic_cache, "CACHE_ENABLED", True)
    with _engine.begin() as conn:
        conn.execute(Base.metadata.tables["enrichment_records"].delete())
    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _override_get_db
    # a limiter that never trips — we're testing the cache, not the limiter
    monkeypatch.setattr(main_module, "rate_limiter", RateLimiter(per_minute=10000, per_day=100000))
    semantic_cache.reset_stats()
    try:
        yield
    finally:
        if previous is not None:
            app.dependency_overrides[get_db] = previous
        else:
            app.dependency_overrides.pop(get_db, None)


# --- unit: lookup() ----------------------------------------------------------


def test_lookup_hit_reconstructs_the_stored_result():
    db = _Session()
    _seed(db, "UPI/SWIGGY/Payment", SEED_VEC, merchant="Swiggy", category="food_delivery")
    hit = semantic_cache.lookup(db, SEED_VEC)  # identical vector → cosine 1.0
    db.close()
    assert hit is not None
    result, score = hit
    assert isinstance(result, TransactionEnrichment)
    assert result.merchant == "Swiggy"
    assert result.category == "food_delivery"
    assert score >= semantic_cache.CACHE_SIMILARITY_THRESHOLD


def test_lookup_below_threshold_is_a_miss():
    db = _Session()
    _seed(db, "UPI/SWIGGY/Payment", SEED_VEC)
    assert semantic_cache.lookup(db, ORTHOGONAL_VEC) is None  # cosine 0 < 0.985
    db.close()


def test_lookup_none_embedding_is_a_miss():
    db = _Session()
    _seed(db, "UPI/SWIGGY/Payment", SEED_VEC)
    assert semantic_cache.lookup(db, None) is None  # embed outage → no match possible
    db.close()


def test_lookup_degrades_on_bad_data_instead_of_raising():
    db = _Session()
    # a row whose embedding is not valid JSON → json.loads would raise mid-loop
    db.add(EnrichmentRecord(
        narration="x", merchant="M", category="other", transaction_type="UPI",
        confidence=0.5, embedding="not-json",
    ))
    db.commit()
    assert semantic_cache.lookup(db, SEED_VEC) is None  # swallowed → miss, never a 500
    db.close()


def test_stats_count_hits_and_misses():
    db = _Session()
    _seed(db, "UPI/SWIGGY/Payment", SEED_VEC)
    semantic_cache.lookup(db, SEED_VEC)        # hit
    semantic_cache.lookup(db, ORTHOGONAL_VEC)  # miss
    semantic_cache.lookup(db, None)            # miss
    db.close()
    s = semantic_cache.get_stats()
    assert s["hits"] == 1 and s["misses"] == 2 and s["lookups"] == 3
    assert abs(s["hit_rate"] - 1 / 3) < 1e-9
    assert s["threshold"] == semantic_cache.CACHE_SIMILARITY_THRESHOLD


# --- integration: /enrich ----------------------------------------------------


def test_enrich_cache_hit_skips_the_llm(monkeypatch):
    db = _Session()
    _seed(db, "UPI/SWIGGY/Payment", SEED_VEC, merchant="Swiggy", category="food_delivery")
    db.close()
    # query embedding resolves to the seeded vector → a hit
    monkeypatch.setattr(main_module.rag, "embed_text", lambda *a, **k: SEED_VEC)
    llm = MagicMock()
    monkeypatch.setattr(main_module, "enrich_narration", llm)

    resp = client.post("/enrich", json={"narration": "UPI/SWIGGY/Payment"})

    assert resp.status_code == 200
    assert resp.json()["merchant"] == "Swiggy"
    llm.assert_not_called()  # the whole point: no generative call on a hit
    assert semantic_cache.get_stats()["hits"] == 1


def test_enrich_cache_miss_calls_the_llm(monkeypatch):
    db = _Session()
    _seed(db, "UPI/SWIGGY/Payment", SEED_VEC)  # exists, but query won't match it
    db.close()
    monkeypatch.setattr(main_module.rag, "embed_text", lambda *a, **k: ORTHOGONAL_VEC)
    llm = MagicMock(return_value=TransactionEnrichment(
        merchant="Amazon", category="shopping", transaction_type="POS", confidence=0.8,
    ))
    monkeypatch.setattr(main_module, "enrich_narration", llm)

    resp = client.post("/enrich", json={"narration": "POS/AMAZON.IN/Purchase"})

    assert resp.status_code == 200
    assert resp.json()["merchant"] == "Amazon"
    llm.assert_called_once()  # below threshold → normal path ran
    assert semantic_cache.get_stats()["hits"] == 0


def test_ops_cache_endpoint_reports_the_hit_rate(monkeypatch):
    from narration_enrichment import auth

    app.dependency_overrides[auth.require_api_key] = lambda: "test-hash"
    try:
        semantic_cache.reset_stats()
        db = _Session()
        _seed(db, "UPI/SWIGGY/Payment", SEED_VEC)
        semantic_cache.lookup(db, SEED_VEC)        # hit
        semantic_cache.lookup(db, ORTHOGONAL_VEC)  # miss
        db.close()
        resp = client.get("/ops/cache")
        assert resp.status_code == 200
        body = resp.json()
        assert body["hits"] == 1 and body["misses"] == 1
        assert abs(body["hit_rate"] - 0.5) < 1e-9
        assert body["threshold"] == semantic_cache.CACHE_SIMILARITY_THRESHOLD
    finally:
        app.dependency_overrides.pop(auth.require_api_key, None)

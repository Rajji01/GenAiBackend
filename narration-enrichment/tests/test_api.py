"""
Integration test: the full FastAPI app through its actual HTTP layer
(request validation, routing, exception handling, response serialization)
— but with the LLM call mocked out and the database swapped for an
in-memory SQLite. No network call, no API key needed, no cost, no leftover
.db file on disk, deterministic every run.

This is the same idea as the Java project's @WebMvcTest slice tests: prove
the HTTP contract works without needing the real external dependencies.
"""

from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from google.genai.errors import APIError
from instructor.core.exceptions import InstructorRetryException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from narration_enrichment.config import get_settings
from narration_enrichment.db import Base, EnrichmentRecord, get_db
from narration_enrichment.main import app, rate_limiter
from narration_enrichment.models import TransactionEnrichment

# In-memory, per-test-run database — never touches the real
# narration_enrichment.db file that dev/prod use.
#
# poolclass=StaticPool is not optional here: SQLite's `:memory:` database
# lives inside one connection, and SQLAlchemy's default pool opens a new
# connection per checkout — so create_all() would create the table on
# connection #1, and the app would then query connection #2, which has
# never seen that table ("no such table: enrichment_records"). StaticPool
# forces every checkout through the same single connection.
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


app.dependency_overrides[get_db] = _override_get_db

client = TestClient(app)


@pytest.fixture(autouse=True)
def _clean_table():
    # Each test starts from an empty table, even though they share one
    # in-memory engine for the whole test run (creating a fresh engine per
    # test would also work, but this is cheaper and just as isolated).
    with _test_engine.begin() as conn:
        conn.execute(Base.metadata.tables["enrichment_records"].delete())
    yield


FAKE_EMBEDDING = [0.1] * 256


@pytest.fixture(autouse=True)
def _mock_embeddings():
    # Applies to every test in this file, not just the RAG-specific ones —
    # without it, every /enrich or /enrich/batch call would make two real
    # embedding API calls. Patched on the rag MODULE (main.py does
    # `from narration_enrichment import rag`, not `from ...rag import
    # embed_text`), which is exactly the boundary Day 5's notes flagged as
    # the one that actually matters.
    with patch("narration_enrichment.rag.embed_text", return_value=FAKE_EMBEDDING):
        yield


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    # Every test in this file shares one process-wide rate_limiter
    # instance (same reason the DB engine is shared) — without a reset,
    # a test running late in the file would inherit call history from
    # every test before it and start failing for a reason that has
    # nothing to do with what it's actually testing.
    rate_limiter.reset()
    yield


def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ui_console_is_open_html_and_renders_via_textcontent():
    # Walk 195 — the thin UI: open (holds no data), served BY the API (no CORS),
    # and its rendering discipline is pinned: data goes through textContent,
    # never innerHTML (DB strings are hostile input — walk 149).
    response = client.get("/ui")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "textContent" in response.text
    # Mention vs use (walk 104's lesson, caught live AGAIN writing this test):
    # a comment in the page legitimately SAYS "never innerHTML" — assert on the
    # usage shape (property access), not the bare word.
    assert ".innerHTML" not in response.text


def test_readiness_is_200_when_db_answers():
    # Walk 65 — readiness checks the DB (SELECT 1) and nothing priced.
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "db": "ok"}


def test_readiness_is_503_when_db_is_unreachable(monkeypatch):
    # Walk 65 — a dead DB must flip readiness to 503 (take me out of
    # rotation) while liveness stays 200 (restarting fixes nothing).
    import narration_enrichment.db as _db

    def _boom():
        raise RuntimeError("db down")

    monkeypatch.setattr(_db, "SessionLocal", _boom)
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "db": "unreachable"}
    # liveness is UNAFFECTED — the two probes answer different questions
    assert client.get("/health").status_code == 200


def test_response_carries_a_generated_correlation_id_when_none_was_sent():
    response = client.get("/health")
    correlation_id = response.headers.get("X-Correlation-Id")
    assert correlation_id is not None
    assert correlation_id != "none"


def test_response_echoes_back_a_caller_supplied_correlation_id():
    response = client.get("/health", headers={"X-Correlation-Id": "caller-chosen-id"})
    assert response.headers["X-Correlation-Id"] == "caller-chosen-id"


def test_enrich_returns_structured_response_when_llm_succeeds():
    fake_result = TransactionEnrichment(
        merchant="Swiggy",
        category="food_delivery",
        transaction_type="UPI",
        confidence=0.95,
    )

    with patch("narration_enrichment.main.enrich_narration", return_value=fake_result):
        response = client.post(
            "/enrich",
            json={"narration": "UPI/P2M/509912345678/PAYTM/SWIGGY BANGALORE/Payment"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["merchant"] == "Swiggy"
    assert body["category"] == "food_delivery"
    assert body["confidence"] == 0.95


def test_enrich_persists_the_result_and_get_enrichments_returns_it():
    fake_result = TransactionEnrichment(
        merchant="Swiggy", category="food_delivery", transaction_type="UPI", confidence=0.95
    )
    with patch("narration_enrichment.main.enrich_narration", return_value=fake_result):
        client.post("/enrich", json={"narration": "UPI/P2M/.../SWIGGY BANGALORE/Payment"})

    response = client.get("/enrichments")
    assert response.status_code == 200
    records = response.json()
    assert len(records) == 1
    assert records[0]["merchant"] == "Swiggy"
    assert "id" in records[0] and "created_at" in records[0]


def test_enrich_rejects_too_short_narration_before_ever_calling_the_llm():
    with patch("narration_enrichment.main.enrich_narration") as mock_enrich:
        response = client.post("/enrich", json={"narration": "ab"})

    assert response.status_code == 422
    # The request never even got as far as the LLM — FastAPI's own
    # request-model validation (min_length=3) short-circuited first.
    mock_enrich.assert_not_called()


def test_enrich_returns_422_when_llm_output_never_validates():
    # No __cause__ set — a genuine shape/validation failure, nothing to do
    # with the provider being unavailable.
    exhausted = InstructorRetryException(
        "model never produced a valid shape after retries",
        n_attempts=3,
        total_usage=None,
    )
    with patch("narration_enrichment.main.enrich_narration", side_effect=exhausted):
        response = client.post(
            "/enrich", json={"narration": "some real-looking narration here"}
        )

    assert response.status_code == 422
    assert "Could not extract" in response.json()["detail"]


def test_enrich_returns_503_when_a_transient_provider_error_exhausts_retries():
    # Week 3 bug: this is the shape .create() ACTUALLY raises when
    # service.py's tenacity retry exhausts on a real 429/503/504 — the
    # original APIError lives in __cause__. Before the fix, this landed
    # in the branch above and returned a misleading 422.
    cause = APIError(503, {"error": {"code": 503, "message": "boom", "status": "UNAVAILABLE"}})
    exhausted = InstructorRetryException("boom", n_attempts=3, total_usage=None)
    exhausted.__cause__ = cause

    with patch("narration_enrichment.main.enrich_narration", side_effect=exhausted):
        response = client.post(
            "/enrich", json={"narration": "some real-looking narration here"}
        )

    assert response.status_code == 503
    assert "temporarily unavailable" in response.json()["detail"]


def test_enrich_returns_504_on_provider_timeout():
    with patch(
        "narration_enrichment.main.enrich_narration",
        side_effect=httpx.ConnectTimeout("timed out"),
    ):
        response = client.post(
            "/enrich", json={"narration": "some real-looking narration here"}
        )

    assert response.status_code == 504


def test_enrich_returns_generic_500_and_never_leaks_the_real_exception_message():
    with patch(
        "narration_enrichment.main.enrich_narration",
        side_effect=RuntimeError("internal detail: db connection string xyz"),
    ):
        response = client.post(
            "/enrich", json={"narration": "some real-looking narration here"}
        )

    assert response.status_code == 500
    assert response.json()["detail"] == "An unexpected error occurred."
    assert "db connection string" not in response.text


def test_batch_rejects_empty_list():
    response = client.post("/enrich/batch", json={"narrations": []})
    assert response.status_code == 422  # min_length=1 on the request model


def test_batch_isolates_a_failing_item_from_the_rest():
    # Item 0 succeeds, item 1 fails outright, item 2 succeeds — proves one
    # bad narration doesn't take down the other 2 in the same batch.
    good = TransactionEnrichment(
        merchant="Swiggy", category="food_delivery", transaction_type="UPI", confidence=0.9
    )
    good2 = TransactionEnrichment(
        merchant="Amazon", category="shopping", transaction_type="POS", confidence=0.9
    )

    with patch(
        "narration_enrichment.main.enrich_narration",
        side_effect=[good, RuntimeError("provider hiccup"), good2],
    ):
        response = client.post(
            "/enrich/batch",
            json={"narrations": ["narration-1", "narration-2", "narration-3"]},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert body["succeeded"] == 2
    assert body["failed"] == 1
    assert body["results"][0]["success"] is True
    assert body["results"][1]["success"] is False
    assert body["results"][1]["error"] == "RuntimeError"
    assert "provider hiccup" not in response.text  # raw message never leaked
    assert body["results"][2]["success"] is True

    # Both successful items should have been persisted, the failed one not.
    stored = client.get("/enrichments").json()
    assert len(stored) == 2


def test_enrich_calls_llm_with_no_context_when_the_history_is_empty():
    # Cold-start case: nothing in the DB yet, so there is nothing honest
    # to retrieve. enrich_narration must be called with both context=None
    # (past-narration RAG, Week 3) and policy_context=None (policy RAG,
    # P2 Day 5) — falling back to exactly Day 3's plain prompt.
    fake_result = TransactionEnrichment(
        merchant="Swiggy", category="food_delivery", transaction_type="UPI", confidence=0.9
    )
    with patch(
        "narration_enrichment.main.enrich_narration", return_value=fake_result
    ) as mock_enrich:
        client.post("/enrich", json={"narration": "UPI/P2M/.../SWIGGY/Payment"})

    mock_enrich.assert_called_once_with(
        "UPI/P2M/.../SWIGGY/Payment", context=None, policy_context=None
    )


def test_enrich_builds_rag_context_from_a_similar_past_record():
    # Seed one prior enrichment whose embedding matches FAKE_EMBEDDING
    # exactly — the mocked embed_text returns that same vector for every
    # call, so cosine similarity is 1.0 and it clears MIN_SIMILARITY.
    import json as _json

    db = _TestSessionLocal()
    db.add(EnrichmentRecord(
        narration="UPI/P2M/OLD/SWIGGY BANGALORE/Payment",
        merchant="Swiggy",
        category="food_delivery",
        transaction_type="UPI",
        confidence=0.9,
        embedding=_json.dumps(FAKE_EMBEDDING),
    ))
    db.commit()
    db.close()

    fake_result = TransactionEnrichment(
        merchant="Swiggy", category="food_delivery", transaction_type="UPI", confidence=0.9
    )
    with patch(
        "narration_enrichment.main.enrich_narration", return_value=fake_result
    ) as mock_enrich:
        client.post("/enrich", json={"narration": "UPI/P2M/NEW/SWIGGY BANGALORE/Payment"})

    _, kwargs = mock_enrich.call_args
    assert kwargs["context"] is not None
    assert "SWIGGY BANGALORE/Payment" in kwargs["context"]
    assert "food_delivery" in kwargs["context"]


def test_enrich_degrades_gracefully_when_embedding_call_fails():
    # RAG is an enhancement, not the critical path. If the embedding call
    # itself is down, /enrich must still succeed — just without context.
    fake_result = TransactionEnrichment(
        merchant="Swiggy", category="food_delivery", transaction_type="UPI", confidence=0.9
    )
    with patch("narration_enrichment.rag.embed_text", side_effect=RuntimeError("embedding API down")):
        with patch(
            "narration_enrichment.main.enrich_narration", return_value=fake_result
        ) as mock_enrich:
            response = client.post("/enrich", json={"narration": "UPI/P2M/.../SWIGGY/Payment"})

    assert response.status_code == 200
    # Both retrievals degrade to None when the embed call itself dies —
    # policy retrieval piggybacks on the same query embedding, so a dead
    # embed means neither block gets built.
    mock_enrich.assert_called_once_with(
        "UPI/P2M/.../SWIGGY/Payment", context=None, policy_context=None
    )


def test_enrich_returns_429_with_retry_after_once_the_rate_limit_is_exhausted():
    fake_result = TransactionEnrichment(
        merchant="Swiggy", category="food_delivery", transaction_type="UPI", confidence=0.9
    )
    # Exhaust the per-minute quota by hand rather than firing real
    # requests until it trips — cheaper, and the point being tested is
    # the route's response to an already-exhausted limiter, not the
    # limiter's own counting (that's test_rate_limiter.py's job).
    settings = get_settings()
    for _ in range(settings.enrich_rate_limit_per_minute):
        rate_limiter.acquire()

    with patch("narration_enrichment.main.enrich_narration", return_value=fake_result) as mock_enrich:
        response = client.post("/enrich", json={"narration": "one narration too many"})

    assert response.status_code == 429
    assert response.headers["Retry-After"]
    assert int(response.headers["Retry-After"]) > 0
    # The whole point: the LLM is never called once the limit is hit —
    # this is a local, free rejection, not a wasted call to the provider.
    mock_enrich.assert_not_called()


def test_enrich_batch_isolates_items_that_land_after_the_rate_limit_trips():
    settings = get_settings()
    good = TransactionEnrichment(
        merchant="Swiggy", category="food_delivery", transaction_type="UPI", confidence=0.9
    )
    # Leave room for exactly one more call before the batch runs.
    for _ in range(settings.enrich_rate_limit_per_minute - 1):
        rate_limiter.acquire()

    with patch("narration_enrichment.main.enrich_narration", return_value=good):
        response = client.post(
            "/enrich/batch",
            json={"narrations": ["narration-1", "narration-2"]},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["results"][0]["success"] is True  # used the one remaining slot
    assert body["results"][1]["success"] is False
    assert body["results"][1]["error"] == "RateLimitExceededError"

    # The enrichment itself is still persisted, just with no embedding —
    # meaning it won't be retrievable as a future RAG example either, a
    # soft degradation rather than a hard failure.
    stored = client.get("/enrichments").json()
    assert len(stored) == 1


def test_stats_on_an_empty_table_reports_zero_and_no_average():
    response = client.get("/stats")

    assert response.status_code == 200
    body = response.json()
    assert body["total_enrichments"] == 0
    assert body["average_confidence"] is None
    assert body["category_breakdown"] == []


def test_stats_reflects_persisted_enrichments_and_rate_limiter_headroom():
    settings = get_settings()
    swiggy = TransactionEnrichment(
        merchant="Swiggy", category="food_delivery", transaction_type="UPI", confidence=0.8
    )
    amazon = TransactionEnrichment(
        merchant="Amazon", category="shopping", transaction_type="POS", confidence=0.6
    )
    with patch("narration_enrichment.main.enrich_narration", side_effect=[swiggy, amazon]):
        client.post("/enrich", json={"narration": "narration-1"})
        client.post("/enrich", json={"narration": "narration-2"})

    response = client.get("/stats")

    assert response.status_code == 200
    body = response.json()
    assert body["total_enrichments"] == 2
    assert body["average_confidence"] == pytest.approx(0.7)
    assert {"category": "food_delivery", "count": 1} in body["category_breakdown"]
    assert {"category": "shopping", "count": 1} in body["category_breakdown"]
    # Two real /enrich calls above should have consumed two slots from
    # the per-minute window — /stats reporting this without itself
    # calling the LLM is the entire point of exposing rate_limiter.remaining().
    assert body["rate_limit_remaining_this_minute"] == settings.enrich_rate_limit_per_minute - 2


# --- GET /metrics (§3-14 walk 47: Prometheus text exposition) ------------------


def test_metrics_requires_api_key():
    from narration_enrichment.main import app as _app

    r = client.get("/metrics")
    assert r.status_code == 401


def test_metrics_renders_prometheus_text_with_the_in_process_signals():
    from narration_enrichment import auth as _auth
    from narration_enrichment.main import app as _app

    _app.dependency_overrides[_auth.require_api_key] = lambda: "test-hash"
    try:
        r = client.get("/metrics")
    finally:
        _app.dependency_overrides.pop(_auth.require_api_key, None)

    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/plain")
    body = r.text
    # Exposition contract: every metric ships its HELP and TYPE lines.
    for name, metric_type in [
        ("narration_semantic_cache_hits_total", "counter"),
        ("narration_semantic_cache_misses_total", "counter"),
        ("narration_semantic_cache_stale_skips_total", "counter"),
        ("narration_semantic_cache_enabled", "gauge"),
        ("narration_llm_circuit_state", "gauge"),
        ("narration_enrich_in_flight", "gauge"),
        ("narration_enrich_in_flight_max", "gauge"),
        ("narration_mcp_buckets", "gauge"),
        ("narration_build_info", "gauge"),
        ("narration_uptime_seconds", "gauge"),
    ]:
        assert f"# TYPE {name} {metric_type}" in body, name
        assert f"# HELP {name} " in body, name
    # Suite posture is visible THROUGH the metrics: the conftest default
    # disables the semantic cache (walk 29), the breaker starts CLOSED,
    # and nothing is in flight during this GET.
    assert "narration_semantic_cache_enabled 0" in body
    assert "narration_llm_circuit_state 0" in body
    assert "narration_enrich_in_flight 0" in body
    # walk 112: build identity rides the scrape — constant-1 gauge, the
    # label is the payload; unstamped runs say so honestly ("unknown"),
    # and uptime is a real positive number (a fresh deploy ~0, never negative).
    assert 'narration_build_info{git_sha="unknown"} 1' in body
    import re as _re

    m = _re.search(r"narration_uptime_seconds (\d+(?:\.\d+)?)\n", body)
    assert m and float(m.group(1)) >= 0.0


# --- GET /ops/version (§3-14 walk 79: deploy identification) -------------------


def test_ops_version_requires_api_key():
    assert client.get("/ops/version").status_code == 401


def test_ops_version_reports_sha_start_and_monotone_uptime():
    from narration_enrichment import auth as _auth
    from narration_enrichment.main import app as _app

    _app.dependency_overrides[_auth.require_api_key] = lambda: "test-hash"
    try:
        first = client.get("/ops/version").json()
        second = client.get("/ops/version").json()
    finally:
        _app.dependency_overrides.pop(_auth.require_api_key, None)

    assert first["app"] == "narration-enrichment"
    # No GIT_SHA injected in the suite -> the HONEST default, never a guess.
    assert first["git_sha"] == "unknown"
    # started_at is fixed at process start: identical across calls...
    assert first["started_at"] == second["started_at"]
    # ...while uptime only grows (the new-build vs old-process distinction).
    assert second["uptime_seconds"] >= first["uptime_seconds"] >= 0.0


# --- POST /ops/backfill-embeddings (§3-14 walk 128: embed-outage repair) --------


def _seed_missing_embedding_rows(n: int) -> None:
    db = _TestSessionLocal()
    db.query(EnrichmentRecord).delete(synchronize_session=False)
    for i in range(n):
        db.add(EnrichmentRecord(
            narration=f"UPI/OUTAGE-{i}/Payment", merchant="M", category="other",
            transaction_type="UPI", confidence=0.5, embedding=None,
        ))
    db.commit()
    db.close()


def test_ops_backfill_requires_api_key():
    assert client.post("/ops/backfill-embeddings").status_code == 401


def test_ops_backfill_fills_missing_rows_and_reports_counts(monkeypatch):
    from narration_enrichment import auth as _auth, rag as _rag

    _seed_missing_embedding_rows(2)
    monkeypatch.setattr(_rag, "embed_text", lambda *a, **k: [0.1, 0.2, 0.3])
    app.dependency_overrides[_auth.require_api_key] = lambda: "test-hash"
    try:
        body = client.post("/ops/backfill-embeddings?limit=99999").json()
    finally:
        app.dependency_overrides.pop(_auth.require_api_key, None)

    # limit clamps to 50 (caps are API) — irrelevant here, 2 rows exist.
    assert body == {
        "missing_before": 2, "attempted": 2, "filled": 2,
        "remaining": 0, "stopped_on_error": None,
    }
    db = _TestSessionLocal()
    rows = db.query(EnrichmentRecord).all()
    assert all(r.embedding is not None for r in rows)  # actually persisted
    db.close()


def test_ops_backfill_stops_on_first_embed_failure(monkeypatch):
    from narration_enrichment import auth as _auth, rag as _rag

    _seed_missing_embedding_rows(3)
    calls = {"n": 0}

    def _flaky_embed(*a, **k):
        calls["n"] += 1
        if calls["n"] >= 2:
            raise TimeoutError("still down")
        return [0.1, 0.2, 0.3]

    monkeypatch.setattr(_rag, "embed_text", _flaky_embed)
    app.dependency_overrides[_auth.require_api_key] = lambda: "test-hash"
    try:
        body = client.post("/ops/backfill-embeddings").json()
    finally:
        app.dependency_overrides.pop(_auth.require_api_key, None)

    # One fill landed, the failure STOPPED the bite (provider still sick —
    # burning the rest buys nothing), class name only, remaining honest.
    assert body == {
        "missing_before": 3, "attempted": 2, "filled": 1,
        "remaining": 2, "stopped_on_error": "TimeoutError",
    }
    assert calls["n"] == 2  # third row never attempted

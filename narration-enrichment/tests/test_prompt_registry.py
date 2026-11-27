"""
Walk 40 — prompt versioning: prompts are deployable artifacts.

The contract: a prompt template's version is DERIVED from its content
(editing the text IS the bump; forgetting to bump is impossible), every
enrich/chat llm_calls row carries the version that produced it, and
/ops/llm shows today's seen versions next to the registry's current
ones — the pair a quality regression bisects over.
"""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import narration_enrichment.main as main_module
from narration_enrichment import auth, prompt_registry
from narration_enrichment.db import Base, LlmCall, get_db, insert_api_key
from narration_enrichment.main import app
from narration_enrichment.models import TransactionEnrichment
from narration_enrichment.rate_limiter import RateLimiter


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
RAW_KEY = "prompt-registry-test-key"


@pytest.fixture(autouse=True)
def _harness(monkeypatch):
    with _test_engine.begin() as conn:
        for table in ("llm_calls", "enrichment_records", "api_keys"):
            conn.execute(Base.metadata.tables[table].delete())
    db = _TestSessionLocal()
    try:
        insert_api_key(db, key_hash=auth.hash_key(RAW_KEY), label="prompt-tests")
    finally:
        db.close()
    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _override_get_db
    monkeypatch.setattr(main_module, "rate_limiter", RateLimiter(per_minute=1000, per_day=10000))
    monkeypatch.setattr("narration_enrichment.db.SessionLocal", _TestSessionLocal)
    try:
        yield
    finally:
        if previous is not None:
            app.dependency_overrides[get_db] = previous
        else:
            app.dependency_overrides.pop(get_db, None)


# --- the registry itself ---------------------------------------------------------


def test_version_is_derived_and_stable():
    v1 = prompt_registry._derive_version("You are a helpful assistant.")
    v2 = prompt_registry._derive_version("You are a helpful assistant.")
    assert v1 == v2
    assert len(v1) == 12


def test_editing_the_template_is_the_version_bump():
    before = prompt_registry._derive_version("Classify this narration.")
    after = prompt_registry._derive_version("Classify this narration carefully.")
    assert before != after  # forgetting to bump is impossible


def test_reregistering_same_text_is_a_noop_but_different_text_raises():
    spec = prompt_registry.register("test_surface", "same text")
    assert prompt_registry.register("test_surface", "same text") == spec
    with pytest.raises(ValueError):
        prompt_registry.register("test_surface", "DIFFERENT text")
    del prompt_registry._REGISTRY["test_surface"]  # leave no trace for other tests


def test_the_live_surfaces_are_registered():
    # service.py and chat_service.py register at import — the two
    # user-facing surfaces are versioned from process start.
    active = prompt_registry.active_versions()
    assert "enrich" in active
    assert "chat" in active


# --- the stamp on the wire rows ----------------------------------------------------


def _result() -> TransactionEnrichment:
    return TransactionEnrichment(
        merchant="Swiggy", category="food_delivery", transaction_type="upi",
        confidence=0.9, human_narration="Order at Swiggy",
    )


def test_enrich_rows_carry_the_registered_version():
    fake_client = type("C", (), {})()
    fake_client.create_with_completion = lambda **kw: (_result(), object())
    with patch("narration_enrichment.rag.embed_text", return_value=[0.1] * 8), patch(
        "narration_enrichment.model_router.client_for", return_value=fake_client
    ):
        r = client.post("/enrich", json={"narration": "UPI/SWIGGY/Payment"})

    assert r.status_code == 200
    db = _TestSessionLocal()
    try:
        row = db.query(LlmCall).filter(LlmCall.surface == "enrich").one()
    finally:
        db.close()
    assert row.prompt_version == prompt_registry.get("enrich").version


def test_ops_llm_shows_seen_versions_next_to_active_ones():
    fake_client = type("C", (), {})()
    fake_client.create_with_completion = lambda **kw: (_result(), object())
    with patch("narration_enrichment.rag.embed_text", return_value=[0.1] * 8), patch(
        "narration_enrichment.model_router.client_for", return_value=fake_client
    ):
        client.post("/enrich", json={"narration": "UPI/SWIGGY/Payment"})

    ops = client.get("/ops/llm", headers={"X-API-Key": RAW_KEY}).json()
    enrich_version = prompt_registry.get("enrich").version
    assert ops["active_prompts"]["enrich"] == enrich_version
    assert ops["active_prompts"]["chat"] == prompt_registry.get("chat").version
    assert ops["surfaces"]["enrich"]["prompt_versions"] == [enrich_version]


def test_unversioned_surface_reads_none_not_fake():
    # A row written without a version (a surface not yet registered —
    # the dispute/judge scope flag) must roll up as None, never "".
    db = _TestSessionLocal()
    try:
        db.add(LlmCall(surface="dispute_judge", model="m", latency_ms=5, outcome="ok"))
        db.commit()
    finally:
        db.close()
    ops = client.get("/ops/llm", headers={"X-API-Key": RAW_KEY}).json()
    assert ops["surfaces"]["dispute_judge"]["prompt_versions"] is None

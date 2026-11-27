"""
Walk 39 — shadow-mode model evaluation: the safe model-rollout primitive.

The contract under test (shadow.py docstring): the user's response is
byte-identical with the shadow on or off; the candidate sees the SAME
prompt inputs; a candidate failure is a recorded result, never an
incident; the experiment carries its own spend bound and never touches
the breaker or the user rate limiter.
"""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import narration_enrichment.main as main_module
from narration_enrichment import auth, config, shadow
from narration_enrichment.circuit_breaker import llm_breaker
from narration_enrichment.db import Base, ShadowRun, get_db, insert_api_key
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
RAW_KEY = "shadow-test-key"
CANDIDATE = "gemini-candidate"


def _result(merchant="Swiggy", category="food_delivery", confidence=0.9) -> TransactionEnrichment:
    return TransactionEnrichment(
        merchant=merchant, category=category, transaction_type="upi",
        confidence=confidence, human_narration=f"Order at {merchant}",
    )


@pytest.fixture(autouse=True)
def _harness(monkeypatch):
    with _test_engine.begin() as conn:
        for table in ("shadow_runs", "llm_calls", "enrichment_records", "api_keys", "idempotency_keys"):
            conn.execute(Base.metadata.tables[table].delete())
    db = _TestSessionLocal()
    try:
        insert_api_key(db, key_hash=auth.hash_key(RAW_KEY), label="shadow-tests")
    finally:
        db.close()
    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _override_get_db
    monkeypatch.setattr(main_module, "rate_limiter", RateLimiter(per_minute=1000, per_day=10000))
    # run_shadow writes through its own session (post-response, the
    # request session is gone) — redirect it at the test engine, which
    # is itself part of the contract under test.
    monkeypatch.setattr("narration_enrichment.db.SessionLocal", _TestSessionLocal)
    try:
        yield
    finally:
        config.get_settings.cache_clear()
        if previous is not None:
            app.dependency_overrides[get_db] = previous
        else:
            app.dependency_overrides.pop(get_db, None)


def _enable_shadow(monkeypatch, **env):
    monkeypatch.setenv("SHADOW_MODEL", CANDIDATE)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    config.get_settings.cache_clear()


def _llm_mock(primary=None, shadow_result=None, shadow_raises=None):
    """One seam for both calls: the primary path and the shadow both go
    through service._call_llm — the candidate is told apart by model."""
    primary = primary or _result()

    def fake(narration, context=None, policy_context=None, model=None, surface="enrich"):
        if model == CANDIDATE:
            if shadow_raises is not None:
                raise shadow_raises
            return shadow_result or _result()
        return primary

    return fake


def _rows() -> list[ShadowRun]:
    db = _TestSessionLocal()
    try:
        return db.query(ShadowRun).order_by(ShadowRun.id.asc()).all()
    finally:
        db.close()


def _post(narration="UPI/SWIGGY/Payment"):
    return client.post("/enrich", json={"narration": narration})


# --- the default: off means OFF -----------------------------------------------


def test_shadow_off_by_default_one_call_zero_rows():
    with patch("narration_enrichment.rag.embed_text", return_value=[0.1] * 8), patch(
        "narration_enrichment.service._call_llm", side_effect=_llm_mock()
    ) as llm:
        r = _post()

    assert r.status_code == 200
    assert llm.call_count == 1
    assert _rows() == []


# --- the experiment, running ----------------------------------------------------


def test_shadow_never_changes_the_response_and_records_agreement(monkeypatch):
    _enable_shadow(monkeypatch)
    primary = _result(category="food_delivery")
    with patch("narration_enrichment.rag.embed_text", return_value=[0.1] * 8), patch(
        "narration_enrichment.service._call_llm",
        side_effect=_llm_mock(primary=primary, shadow_result=_result(category="food_delivery")),
    ) as llm:
        r = _post()

    assert r.status_code == 200
    assert r.json()["category"] == "food_delivery"  # the primary's answer, always
    assert llm.call_count == 2
    rows = _rows()
    assert len(rows) == 1
    assert rows[0].outcome == "ok"
    assert rows[0].agreed is True
    assert rows[0].shadow_model == CANDIDATE
    # The candidate was called AS the candidate, on its own telemetry surface.
    shadow_call = llm.call_args_list[1]
    assert shadow_call.kwargs["model"] == CANDIDATE
    assert shadow_call.kwargs["surface"] == "shadow"


def test_shadow_sees_the_same_prompt_inputs_as_the_primary(monkeypatch):
    # A different context would confound the comparison — the first three
    # arguments (narration, context, policy_context) must be identical
    # across the two calls.
    _enable_shadow(monkeypatch)
    with patch("narration_enrichment.rag.embed_text", return_value=[0.1] * 8), patch(
        "narration_enrichment.service._call_llm", side_effect=_llm_mock()
    ) as llm:
        _post("UPI/SWIGGY/Payment")

    primary_call, shadow_call = llm.call_args_list
    assert primary_call.args[0] == shadow_call.args[0]  # same (redacted) narration
    assert primary_call.args[1] == shadow_call.args[1]  # same retrieval context
    assert primary_call.args[2] == shadow_call.args[2]  # same policy context


def test_candidate_failure_is_a_recorded_result_not_an_incident(monkeypatch):
    _enable_shadow(monkeypatch)
    with patch("narration_enrichment.rag.embed_text", return_value=[0.1] * 8), patch(
        "narration_enrichment.service._call_llm",
        side_effect=_llm_mock(shadow_raises=RuntimeError("candidate exploded")),
    ):
        r = _post()

    assert r.status_code == 200  # the user never finds out
    rows = _rows()
    assert rows[0].outcome == "error"
    assert rows[0].error == "RuntimeError"  # class name only, never the message
    assert rows[0].agreed is None  # unknown, never a fake False
    # An experiment must not be able to degrade production posture.
    assert llm_breaker.state == "CLOSED"


def test_disagreement_is_recorded_and_rolled_up(monkeypatch):
    _enable_shadow(monkeypatch)
    with patch("narration_enrichment.rag.embed_text", return_value=[0.1] * 8), patch(
        "narration_enrichment.service._call_llm",
        side_effect=_llm_mock(
            primary=_result(category="food_delivery", confidence=0.9),
            shadow_result=_result(category="shopping", confidence=0.6),
        ),
    ):
        _post()

    assert _rows()[0].agreed is False
    ops = client.get("/ops/shadow", headers={"X-API-Key": RAW_KEY}).json()
    assert ops["agreement_rate"] == 0.0
    assert ops["category_agreement_rate"] == 0.0
    assert ops["avg_confidence_delta"] == pytest.approx(-0.3)
    assert len(ops["disagreements"]) == 1
    assert ops["disagreements"][0]["shadow_category"] == "shopping"


# --- the spend bounds ------------------------------------------------------------


def test_daily_cap_stops_the_experiment_not_the_product(monkeypatch):
    _enable_shadow(monkeypatch, SHADOW_DAILY_CAP="1")
    with patch("narration_enrichment.rag.embed_text", return_value=[0.1] * 8), patch(
        "narration_enrichment.service._call_llm", side_effect=_llm_mock()
    ) as llm:
        _post("UPI/SWIGGY/Payment one")
        r = _post("UPI/SWIGGY/Payment two")

    assert r.status_code == 200  # the product is untouched by the cap
    assert llm.call_count == 3  # 2 primary + only 1 shadow
    assert len(_rows()) == 1


def test_sample_percent_zero_shadows_nothing(monkeypatch):
    _enable_shadow(monkeypatch, SHADOW_SAMPLE_PERCENT="0")
    with patch("narration_enrichment.rag.embed_text", return_value=[0.1] * 8), patch(
        "narration_enrichment.service._call_llm", side_effect=_llm_mock()
    ) as llm:
        _post()

    assert llm.call_count == 1
    assert _rows() == []


def test_sampling_is_deterministic_per_narration():
    decisions = {shadow._sampled("UPI/SWIGGY/Payment", 50.0) for _ in range(20)}
    assert len(decisions) == 1  # sticky: same input, same side, every time


def test_shadowing_the_primary_with_itself_is_refused(monkeypatch):
    monkeypatch.setenv("SHADOW_MODEL", config.get_settings().model_name)
    config.get_settings.cache_clear()
    with patch("narration_enrichment.rag.embed_text", return_value=[0.1] * 8), patch(
        "narration_enrichment.service._call_llm", side_effect=_llm_mock()
    ) as llm:
        _post()

    assert llm.call_count == 1
    assert _rows() == []


def test_batch_path_never_shadows(monkeypatch):
    _enable_shadow(monkeypatch)
    with patch("narration_enrichment.rag.embed_text", return_value=[0.1] * 8), patch(
        "narration_enrichment.service._call_llm", side_effect=_llm_mock()
    ) as llm:
        r = client.post("/enrich/batch", json={"narrations": ["UPI/SWIGGY/Payment"]})

    assert r.status_code == 200
    assert llm.call_count == 1
    assert _rows() == []


# --- the rollup's honesty ---------------------------------------------------------


def test_ops_shadow_is_auth_gated_and_empty_means_none_not_zero(monkeypatch):
    assert client.get("/ops/shadow").status_code == 401

    _enable_shadow(monkeypatch)
    ops = client.get("/ops/shadow", headers={"X-API-Key": RAW_KEY}).json()
    assert ops["enabled"] is True
    assert ops["shadow_model"] == CANDIDATE
    assert ops["runs_today"] == 0
    assert ops["agreement_rate"] is None  # no evidence, never a fake 0.0
    assert ops["category_agreement_rate"] is None
    assert ops["avg_confidence_delta"] is None
    assert ops["cap_remaining"] == ops["daily_cap"]

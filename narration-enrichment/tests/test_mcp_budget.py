"""
Per-key MCP call budget (Walk 8) — the token bucket + its /mcp wiring.

Pins: burst-then-refuse semantics, exact retry-after arithmetic, lazy refill
against an injectable clock, per-key isolation (one greedy client starves
only itself), and the transport policy: a budget refusal is a JSON-RPC
error (RATE_LIMITED, server range), discovery stays unmetered, and the
refused call never reaches the protocol core. No network.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import narration_enrichment.main as main_module
from narration_enrichment import auth, mcp_server, token_bucket
from narration_enrichment.db import Base, EnrichmentRecord, get_db, insert_api_key
from narration_enrichment.main import app
from narration_enrichment.token_bucket import TokenBucket

_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
_Session = sessionmaker(bind=_engine, autoflush=False, autocommit=False)
Base.metadata.create_all(_engine)


def _override():
    db = _Session()
    try:
        yield db
    finally:
        db.close()


client = TestClient(app)


@pytest.fixture(autouse=True)
def _wire():
    prev = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _override
    with _engine.begin() as conn:
        conn.execute(Base.metadata.tables["api_keys"].delete())
        conn.execute(Base.metadata.tables["enrichment_records"].delete())
    db = _Session()
    db.add(EnrichmentRecord(narration="x", merchant="Swiggy", category="food_delivery",
                            transaction_type="UPI", confidence=0.9))
    db.commit(); db.close()
    try:
        yield
    finally:
        if prev is not None:
            app.dependency_overrides[get_db] = prev
        else:
            app.dependency_overrides.pop(get_db, None)


def _key() -> str:
    raw = auth.generate_raw_key()
    db = _Session(); insert_api_key(db, key_hash=auth.hash_key(raw), label="t"); db.close()
    return raw


class FakeClock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


# --- unit: TokenBucket --------------------------------------------------------


def test_burst_up_to_capacity_then_refused_with_exact_retry_after():
    clock = FakeClock()
    bucket = TokenBucket(capacity=3, refill_per_sec=0.5, clock=clock)
    assert all(bucket.try_acquire("k")[0] for _ in range(3))  # the burst
    allowed, retry_after = bucket.try_acquire("k")
    assert allowed is False
    # 0 tokens left, rate 0.5/s → exactly 2s until one token exists.
    assert retry_after == pytest.approx(2.0)


def test_lazy_refill_restores_tokens_and_caps_at_capacity():
    clock = FakeClock()
    bucket = TokenBucket(capacity=3, refill_per_sec=0.5, clock=clock)
    for _ in range(3):
        bucket.try_acquire("k")
    clock.t += 2.0  # exactly one token refilled
    assert bucket.try_acquire("k") == (True, 0.0)
    assert bucket.try_acquire("k")[0] is False  # and only one
    clock.t += 10_000.0  # a long sleep refills to CAPACITY, never beyond
    assert all(bucket.try_acquire("k")[0] for _ in range(3))
    assert bucket.try_acquire("k")[0] is False


def test_per_key_isolation():
    bucket = TokenBucket(capacity=2, refill_per_sec=1.0, clock=FakeClock())
    bucket.try_acquire("greedy"); bucket.try_acquire("greedy")
    assert bucket.try_acquire("greedy")[0] is False  # greedy starved itself
    assert bucket.try_acquire("polite")[0] is True   # everyone else unaffected


def test_constructor_rejects_nonsense():
    with pytest.raises(ValueError):
        TokenBucket(capacity=0)
    with pytest.raises(ValueError):
        TokenBucket(refill_per_sec=0)


# --- integration: POST /mcp ----------------------------------------------------


def _call(raw_key: str, req_id: int = 1):
    return client.post(
        "/mcp",
        headers={"X-API-Key": raw_key},
        json={"jsonrpc": "2.0", "id": req_id, "method": "tools/call",
              "params": {"name": "count_transactions", "arguments": {}}},
    )


def test_exhausted_budget_returns_jsonrpc_rate_limited(monkeypatch):
    # a tiny bucket so the test doesn't fire 20 warm-up calls
    monkeypatch.setattr(token_bucket, "mcp_budget", TokenBucket(capacity=2, refill_per_sec=1.0))
    raw = _key()
    assert "result" in _call(raw, 1).json()
    assert "result" in _call(raw, 2).json()
    refused = _call(raw, 3).json()
    assert refused["error"]["code"] == mcp_server.RATE_LIMITED
    assert "retry after" in refused["error"]["message"]
    assert refused["id"] == 3  # the refusal still correlates to the request


def test_refused_call_never_reaches_the_protocol_core(monkeypatch):
    monkeypatch.setattr(token_bucket, "mcp_budget", TokenBucket(capacity=1, refill_per_sec=1.0))
    raw = _key()
    _call(raw, 1)

    def _boom(*a, **k):  # if the core runs on a refused call, fail loudly
        raise AssertionError("handle_message must not run for a rate-limited call")

    monkeypatch.setattr(main_module.mcp_server, "handle_message", _boom)
    refused = _call(raw, 2).json()
    assert refused["error"]["code"] == mcp_server.RATE_LIMITED


def test_discovery_is_unmetered(monkeypatch):
    # capacity 1, spent — discovery must still answer (it's not a work method).
    monkeypatch.setattr(token_bucket, "mcp_budget", TokenBucket(capacity=1, refill_per_sec=1.0))
    raw = _key()
    _call(raw, 1)
    r = client.post("/mcp", json={"jsonrpc": "2.0", "id": 9, "method": "tools/list"})
    assert "result" in r.json()

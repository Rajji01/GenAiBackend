"""
PII redaction guardrail — identifiers never reach the LLM, the embeddings, the
DB, or the logs.

Prod-reality / FDE question: "the customer's statements carry card + account
numbers — does any of that leak to the third-party model or the vector store?"
Answer: no. These tests pin the masking and that /enrich persists + sends only
redacted text. No network: embed + LLM mocked.
"""

import json
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import narration_enrichment.main as main_module
from narration_enrichment import pii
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


@pytest.fixture(autouse=True)
def _harness(monkeypatch):
    with _engine.begin() as conn:
        conn.execute(Base.metadata.tables["enrichment_records"].delete())
    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _override_get_db
    monkeypatch.setattr(main_module, "rate_limiter", RateLimiter(per_minute=10000, per_day=100000))
    try:
        yield
    finally:
        if previous is not None:
            app.dependency_overrides[get_db] = previous
        else:
            app.dependency_overrides.pop(get_db, None)


# --- unit: redact() ----------------------------------------------------------


def test_card_number_is_masked():
    out, tags = pii.redact("POS 4111 1111 1111 1111 AMAZON")
    assert "4111" not in out
    assert "[REDACTED_CARD]" in out
    assert "CARD" in tags
    assert "AMAZON" in out  # the merchant survives — classification still works


def test_account_and_the_classic_sample_number():
    # the README's own sample narration carries a 12-digit id
    out, tags = pii.redact("UPI/P2M/509912345678/PAYTM/SWIGGY BANGALORE/Payment")
    assert "509912345678" not in out
    assert "[REDACTED_ACCT]" in out
    assert "SWIGGY" in out and "PAYTM" in out  # merchants preserved


def test_email_phone_pan_upi_are_masked():
    out, tags = pii.redact("rajat@example.com +91 9876543210 ABCDE1234F rajat@okaxis")
    assert "example.com" not in out and "[REDACTED_EMAIL]" in out
    assert "9876543210" not in out and "[REDACTED_PHONE]" in out
    assert "ABCDE1234F" not in out and "[REDACTED_PAN]" in out
    assert "okaxis" not in out and "[REDACTED_UPI]" in out


def test_plain_merchant_text_is_untouched():
    out, tags = pii.redact("POS/AMAZON.IN/Purchase at store")
    assert out == "POS/AMAZON.IN/Purchase at store"
    assert tags == []


def test_redaction_is_idempotent():
    once, _ = pii.redact("card 4111111111111111")
    twice, _ = pii.redact(once)
    assert once == twice  # placeholders carry no PII to re-match


# --- integration: /enrich never leaks PII ------------------------------------


def test_enrich_sends_and_stores_only_redacted_text(monkeypatch):
    monkeypatch.setattr(main_module.rag, "embed_text", lambda *a, **k: [0.1, 0.2, 0.3])
    captured = {}

    def _fake_enrich(narration, context=None, policy_context=None):
        captured["narration"] = narration
        return TransactionEnrichment(
            merchant="Amazon", category="shopping", transaction_type="POS", confidence=0.8,
        )

    monkeypatch.setattr(main_module, "enrich_narration", _fake_enrich)

    resp = client.post("/enrich", json={"narration": "POS CARD 4111111111111111 AMAZON.IN"})
    assert resp.status_code == 200

    # the model saw redacted text, not the card number
    assert "4111111111111111" not in captured["narration"]
    assert "[REDACTED_CARD]" in captured["narration"]

    # and the persisted row is redacted too
    db = _Session()
    rows = db.query(EnrichmentRecord).all()
    db.close()
    assert len(rows) == 1
    assert "4111111111111111" not in rows[0].narration
    assert "[REDACTED_CARD]" in rows[0].narration

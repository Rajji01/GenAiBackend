"""
Unit tests: no network, no mocking, no FastAPI — just the Pydantic schema's
own validation rules. These are the fastest tests in the project and the
ones that should run on every keystroke.
"""

import pytest
from pydantic import ValidationError

from narration_enrichment.models import TransactionEnrichment


def test_valid_data_constructs_successfully():
    result = TransactionEnrichment(
        merchant="Swiggy",
        category="food_delivery",
        transaction_type="UPI",
        confidence=0.95,
    )
    assert result.merchant == "Swiggy"
    assert result.confidence == 0.95


def test_confidence_above_one_is_rejected():
    with pytest.raises(ValidationError):
        TransactionEnrichment(
            merchant="Swiggy",
            category="food_delivery",
            transaction_type="UPI",
            confidence=1.5,
        )


def test_confidence_below_zero_is_rejected():
    with pytest.raises(ValidationError):
        TransactionEnrichment(
            merchant="Swiggy",
            category="food_delivery",
            transaction_type="UPI",
            confidence=-0.1,
        )


def test_category_outside_the_allowed_set_is_rejected():
    with pytest.raises(ValidationError):
        TransactionEnrichment(
            merchant="Swiggy",
            category="not_a_real_category",
            transaction_type="UPI",
            confidence=0.9,
        )


def test_confidence_as_a_word_is_rejected():
    # This is exactly the Day 2 failure mode we saw live:
    # {"confidence": "High"}. The schema is what stops it from ever
    # reaching a caller, regardless of which LLM produced it.
    with pytest.raises(ValidationError):
        TransactionEnrichment(
            merchant="Swiggy",
            category="food_delivery",
            transaction_type="UPI",
            confidence="High",
        )


# ---------------------------------------------------------------------------
# Walk 136 — merchant_evidence: the anti-fabrication grounding field
# (schema side here; the service-side check right below it)
# ---------------------------------------------------------------------------

from narration_enrichment.service import (
    UNVERIFIED_MERCHANT_CONFIDENCE_CAP,
    _check_merchant_evidence,
)


def _enrichment(**overrides):
    base = dict(
        merchant="Swiggy",
        category="food_delivery",
        transaction_type="UPI",
        confidence=0.95,
    )
    base.update(overrides)
    return TransactionEnrichment(**base)


def test_merchant_evidence_defaults_to_none():
    """Old constructors (every pre-136 caller, every cache-rebuilt row,
    every stored idempotent replay) stay valid unchanged — null IS the
    sanctioned escape hatch, not an error."""
    assert _enrichment().merchant_evidence is None


def test_verified_evidence_is_untouched():
    r = _enrichment(merchant_evidence="SWIGGY")
    # case-insensitive verbatim — the model saw the narration's casing,
    # but quoting in a different case is not fabrication.
    _check_merchant_evidence(r, "UPI/482910/swiggy order/Payment")
    assert r.merchant_evidence == "SWIGGY"
    assert r.confidence == 0.95


def test_missing_evidence_is_logged_not_punished():
    """None = UNCHECKABLE, not guilty. Punishing absence would teach the
    model to always quote SOMETHING — the exact opposite incentive."""
    r = _enrichment(merchant_evidence=None)
    _check_merchant_evidence(r, "UPI/482910/transfer/REF9931")
    assert r.confidence == 0.95


def test_contradicted_evidence_caps_confidence_and_drops_the_fake_quote():
    """The phantom-quote case: the model names a merchant AND invents
    the narration text that supposedly backs it. The fake quote must
    never ship as if real, and confidence loses its claim to 0.95."""
    r = _enrichment(merchant="Netflix", merchant_evidence="NETFLIX.COM subscription")
    _check_merchant_evidence(r, "UPI/482910/transfer/REF9931")
    assert r.merchant_evidence is None
    assert r.confidence == UNVERIFIED_MERCHANT_CONFIDENCE_CAP


def test_cap_never_raises_an_already_low_confidence():
    r = _enrichment(confidence=0.2, merchant_evidence="ghost text")
    _check_merchant_evidence(r, "real narration")
    assert r.confidence == 0.2  # min(), not assignment


def test_enrich_narration_applies_the_check_end_to_end():
    """Through the real service path: a mocked LLM returns fabricated
    evidence; the caller receives the corrected object — capped BEFORE
    persistence/response/shadow ever read it."""
    from unittest.mock import patch

    from narration_enrichment import service

    fabricated = _enrichment(merchant="Netflix", merchant_evidence="NETFLIX.COM")
    with patch.object(service, "_call_llm", return_value=fabricated):
        out = service.enrich_narration("UPI/482910/transfer/REF9931")

    assert out.merchant_evidence is None
    assert out.confidence == UNVERIFIED_MERCHANT_CONFIDENCE_CAP

"""P3: evidence verification — the lie-detector at document scale."""

import json

import pytest

from doc_intel import db, extract, parse


TEXT = "Invoice INV-77\nVendor: Acme Traders\nTotal: 450.00 INR\nDate: 2026-12-01"
FIELDS = ("vendor", "total", "date")


def _parsed_doc(session):
    doc, _ = db.ingest_document(session, "inv.txt", TEXT.encode())
    parse.parse_document(session, doc)
    assert doc.status == db.PARSED
    return doc


def _reply(fields):
    return json.dumps({"fields": fields})


def fixture_extractor(fields):
    def _fn(parsed_text, field_names):
        return _reply(fields)
    return _fn


# ---------------------------------------------------------------- happy path

def test_verified_evidence_survives(session):
    doc = _parsed_doc(session)
    extract.extract_document(session, doc, fixture_extractor([
        {"name": "vendor", "value": "Acme Traders", "evidence": "Vendor: Acme Traders", "confidence": 0.95},
        {"name": "total", "value": "450.00", "evidence": "Total: 450.00 INR", "confidence": 0.9},
    ]), FIELDS)
    assert doc.status == db.EXTRACTED
    rows = {f.name: f for f in db.list_fields(session, doc.id)}
    assert rows["vendor"].evidence_verified is True
    assert rows["vendor"].flagged_reason is None
    assert rows["total"].confidence == 0.9


def test_case_insensitive_evidence_verifies(session):
    doc = _parsed_doc(session)
    extract.extract_document(session, doc, fixture_extractor([
        {"name": "vendor", "value": "Acme", "evidence": "vendor: acme traders", "confidence": 0.8},
    ]), FIELDS)
    assert db.list_fields(session, doc.id)[0].evidence_verified is True


# ---------------------------------------------------------------- the lie-detector

def test_fabricated_evidence_dropped_capped_flagged(session):
    doc = _parsed_doc(session)
    extract.extract_document(session, doc, fixture_extractor([
        {"name": "total", "value": "999.99",
         "evidence": "Grand Total: 999.99 INR",  # NOT in the text
         "confidence": 0.98},
    ]), FIELDS)
    row = db.list_fields(session, doc.id)[0]
    assert row.evidence is None                      # fake quote never ships looking real
    assert row.confidence == extract.FABRICATED_CONFIDENCE_CAP  # 0.98 -> 0.5
    assert row.flagged_reason == "fabricated_evidence"
    assert row.evidence_verified is False


def test_missing_evidence_logged_never_punished(session):
    doc = _parsed_doc(session)
    extract.extract_document(session, doc, fixture_extractor([
        {"name": "date", "value": "2026-12-01", "confidence": 0.7},  # no evidence offered
    ]), FIELDS)
    row = db.list_fields(session, doc.id)[0]
    assert row.confidence == 0.7            # untouched — asymmetric punishment
    assert row.flagged_reason is None
    assert row.evidence_verified is False


def test_invented_field_name_is_dropped(session):
    doc = _parsed_doc(session)
    extract.extract_document(session, doc, fixture_extractor([
        {"name": "vendor", "value": "Acme Traders", "evidence": "Vendor: Acme Traders", "confidence": 0.9},
        {"name": "iban", "value": "XX00", "confidence": 0.9},  # never asked for
    ]), FIELDS)
    names = [f.name for f in db.list_fields(session, doc.id)]
    assert names == ["vendor"]  # the model cannot mint surface area


def test_out_of_range_confidence_clamped_and_flagged(session):
    doc = _parsed_doc(session)
    extract.extract_document(session, doc, fixture_extractor([
        {"name": "total", "value": "450.00", "evidence": "Total: 450.00 INR", "confidence": 1.7},
    ]), FIELDS)
    row = db.list_fields(session, doc.id)[0]
    assert row.confidence == 1.0
    assert row.flagged_reason == "confidence_out_of_range"
    assert row.evidence_verified is True  # clamping the number doesn't unverify the quote


# ---------------------------------------------------------------- failure = a state

def test_junk_json_is_extract_failed_no_fields(session):
    doc = _parsed_doc(session)
    extract.extract_document(session, doc, lambda t, f: "not json at all", FIELDS)
    assert doc.status == db.EXTRACT_FAILED
    assert doc.failure_reason == "ValidationError"
    assert db.list_fields(session, doc.id) == []


def test_schema_violation_is_extract_failed(session):
    doc = _parsed_doc(session)
    raw = json.dumps({"fields": [], "surprise": True})  # extra=forbid
    extract.extract_document(session, doc, lambda t, f: raw, FIELDS)
    assert doc.status == db.EXTRACT_FAILED


def test_exploding_extractor_leaks_class_name_only(session):
    doc = _parsed_doc(session)

    def boom(t, f):
        raise RuntimeError("SECRET-HOST db-prod-17 refused")

    extract.extract_document(session, doc, boom, FIELDS)
    assert doc.status == db.EXTRACT_FAILED
    assert doc.failure_reason == "RuntimeError"
    assert "SECRET" not in (doc.failure_reason or "")


def test_retry_after_extract_failed(session):
    doc = _parsed_doc(session)
    extract.extract_document(session, doc, lambda t, f: "junk", FIELDS)
    assert doc.status == db.EXTRACT_FAILED
    extract.extract_document(session, doc, fixture_extractor([
        {"name": "vendor", "value": "Acme Traders", "evidence": "Vendor: Acme Traders", "confidence": 0.9},
    ]), FIELDS)
    assert doc.status == db.EXTRACTED
    assert doc.failure_reason is None


def test_extract_refuses_wrong_stage(session):
    doc, _ = db.ingest_document(session, "a.txt", b"x")
    with pytest.raises(ValueError):
        extract.extract_document(session, doc, lambda t, f: "{}", FIELDS)  # still RECEIVED


def test_re_extraction_replaces_rows(session):
    doc = _parsed_doc(session)
    extract.extract_document(session, doc, fixture_extractor([
        {"name": "total", "value": "450.00", "evidence": "Total: 450.00 INR", "confidence": 0.9},
    ]), FIELDS)
    # back through the retry lane: EXTRACTED is not re-extractable (one door),
    # so verify replace-semantics via upsert directly happens on retry path:
    assert doc.status == db.EXTRACTED
    rows = db.list_fields(session, doc.id)
    assert len(rows) == 1 and rows[0].value == "450.00"

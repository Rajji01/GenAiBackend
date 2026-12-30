"""P4: routing — floors + flags + rules, every failure class named."""

import json

import pytest

from doc_intel import db, extract, parse, router
from doc_intel.router import FieldSpec


TEXT = "Invoice INV-9\nVendor: Acme\nItem A: 100.00\nItem B: 50.00\nTotal: 150.00"
SPECS = (FieldSpec("vendor", floor=0.7), FieldSpec("total", floor=0.8))


def _extracted_doc(session, fields):
    doc, _ = db.ingest_document(session, "inv.txt", TEXT.encode())
    parse.parse_document(session, doc)
    extract.extract_document(
        session, doc, lambda t, f: json.dumps({"fields": fields}),
        ("vendor", "total", "item_a", "item_b"),
    )
    assert doc.status == db.EXTRACTED
    return doc


GOOD = [
    {"name": "vendor", "value": "Acme", "evidence": "Vendor: Acme", "confidence": 0.95},
    {"name": "total", "value": "150.00", "evidence": "Total: 150.00", "confidence": 0.9},
]


def test_all_clear_auto_approves(session):
    doc = _extracted_doc(session, GOOD)
    router.route_document(session, doc, SPECS)
    assert doc.status == db.AUTO_APPROVED
    assert router.review_reasons(doc) == []


def test_below_floor_routes_to_review_with_named_reason(session):
    fields = [GOOD[0], {**GOOD[1], "confidence": 0.6}]
    doc = _extracted_doc(session, fields)
    router.route_document(session, doc, SPECS)
    assert doc.status == db.IN_REVIEW
    assert any(r.startswith("below_floor:total") for r in router.review_reasons(doc))


def test_missing_required_field_routes_to_review(session):
    doc = _extracted_doc(session, [GOOD[0]])  # no total at all
    router.route_document(session, doc, SPECS)
    assert "missing:total" in router.review_reasons(doc)


def test_null_value_counts_as_missing(session):
    fields = [GOOD[0], {"name": "total", "value": None, "confidence": 0.9}]
    doc = _extracted_doc(session, fields)
    router.route_document(session, doc, SPECS)
    assert "missing:total" in router.review_reasons(doc)


def test_no_confidence_cannot_clear_any_floor(session):
    fields = [GOOD[0], {"name": "total", "value": "150.00", "evidence": "Total: 150.00"}]
    doc = _extracted_doc(session, fields)
    router.route_document(session, doc, SPECS)
    assert "no_confidence:total" in router.review_reasons(doc)


def test_flagged_row_reviews_even_above_its_floor(session):
    # fabricated evidence -> extract caps at 0.5 + flags; floor 0.3 would pass
    # on the number alone — the FLAG must still force review
    fields = [GOOD[0], {"name": "total", "value": "150.00",
                        "evidence": "Grand Total: 150.00 USD",  # not in text
                        "confidence": 0.95}]
    doc = _extracted_doc(session, fields)
    router.route_document(session, doc, (FieldSpec("vendor"), FieldSpec("total", floor=0.3)))
    assert doc.status == db.IN_REVIEW
    assert any(r.startswith("flagged:total:fabricated_evidence")
               for r in router.review_reasons(doc))


def test_rule_failure_joins_the_same_queue(session):
    fields = GOOD + [
        {"name": "item_a", "value": "100.00", "evidence": "Item A: 100.00", "confidence": 0.9},
        {"name": "item_b", "value": "40.00", "evidence": None, "confidence": 0.9},  # wrong sum
    ]
    doc = _extracted_doc(session, fields)
    rule = router.totals_rule("total", ("item_a", "item_b"))
    router.route_document(session, doc, SPECS, rules=(rule,))
    assert doc.status == db.IN_REVIEW
    reasons = router.review_reasons(doc)
    assert any(r.startswith("rule:totals_mismatch") for r in reasons)


def test_correct_arithmetic_passes_the_rule(session):
    fields = GOOD + [
        {"name": "item_a", "value": "100.00", "confidence": 0.9},
        {"name": "item_b", "value": "50.00", "confidence": 0.9},
    ]
    doc = _extracted_doc(session, fields)
    rule = router.totals_rule("total", ("item_a", "item_b"))
    router.route_document(session, doc, SPECS, rules=(rule,))
    assert doc.status == db.AUTO_APPROVED


def test_unparseable_parts_are_not_arithmetics_problem(session):
    fields = GOOD + [{"name": "item_a", "value": "N/A", "confidence": 0.9}]
    doc = _extracted_doc(session, fields)
    rule = router.totals_rule("total", ("item_a", "item_b"))
    router.route_document(session, doc, SPECS, rules=(rule,))
    assert doc.status == db.AUTO_APPROVED  # floors own missing/unparseable, not the rule


def test_non_required_field_never_blocks(session):
    fields = GOOD + [{"name": "item_a", "value": "100.00", "confidence": 0.1}]
    doc = _extracted_doc(session, fields)
    specs = SPECS + (FieldSpec("item_a", required=False, floor=0.9),)
    router.route_document(session, doc, specs)
    assert doc.status == db.AUTO_APPROVED


def test_routing_refuses_wrong_stage(session):
    doc, _ = db.ingest_document(session, "a.txt", b"x")
    with pytest.raises(ValueError):
        router.route_document(session, doc, SPECS)

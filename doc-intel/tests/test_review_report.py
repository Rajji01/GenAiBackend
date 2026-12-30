"""P5: review verbs + audit + candidate mining + the escaped static report."""

import json

import pytest

from doc_intel import db, extract, parse, report, review, router
from doc_intel.router import FieldSpec


def _in_review_doc(session, text="Vendor: Acme\nTotal: 150.00", fields=None):
    doc, _ = db.ingest_document(session, f"inv-{abs(hash(text))}.txt", text.encode())
    parse.parse_document(session, doc)
    fields = fields or [
        {"name": "vendor", "value": "Acme", "evidence": "Vendor: Acme", "confidence": 0.9},
        {"name": "total", "value": "150.00", "confidence": 0.4},  # below floor
    ]
    extract.extract_document(
        session, doc, lambda t, f: json.dumps({"fields": fields}), ("vendor", "total")
    )
    router.route_document(session, doc, (FieldSpec("vendor"), FieldSpec("total", floor=0.8)))
    assert doc.status == db.IN_REVIEW
    return doc


# ---------------------------------------------------------------- verbs

def test_approve_moves_and_audits(session):
    doc = _in_review_doc(session)
    review.approve_document(session, doc, reviewer="rajat")
    assert doc.status == db.APPROVED
    actions = session.query(db.ReviewAction).filter_by(document_id=doc.id).all()
    assert [(a.action, a.reviewer) for a in actions] == [("approve", "rajat")]


def test_reject_records_reason(session):
    doc = _in_review_doc(session)
    review.reject_document(session, doc, reason="illegible scan")
    assert doc.status == db.REJECTED
    action = session.query(db.ReviewAction).filter_by(document_id=doc.id).one()
    assert action.after_value == "illegible scan"


def test_review_verbs_refuse_non_in_review(session):
    doc, _ = db.ingest_document(session, "a.txt", b"x")
    with pytest.raises(ValueError):
        review.approve_document(session, doc)
    with pytest.raises(ValueError):
        review.correct_field(session, doc, "total", "1")


def test_correct_updates_field_audits_and_mines_candidate(session):
    doc = _in_review_doc(session)
    review.correct_field(session, doc, "total", "165.00", reviewer="rajat")
    rows = {f.name: f for f in db.list_fields(session, doc.id)}
    assert rows["total"].value == "165.00"
    assert rows["total"].confidence == 1.0           # human word = certainty
    assert rows["total"].flagged_reason == "human_corrected"
    assert rows["total"].evidence is None            # old quote justified the OLD value

    action = session.query(db.ReviewAction).filter_by(
        document_id=doc.id, action="correct").one()
    assert (action.before_value, action.after_value) == ("150.00", "165.00")

    cands = review.list_candidates(session)
    assert len(cands) == 1
    assert (cands[0].field_name, cands[0].expected_value) == ("total", "165.00")


def test_recorrection_updates_candidate_latest_human_word_wins(session):
    doc = _in_review_doc(session)
    review.correct_field(session, doc, "total", "165.00")
    review.correct_field(session, doc, "total", "166.00")
    cands = review.list_candidates(session)
    assert len(cands) == 1                 # UNIQUE(doc, field) — no duplicate rows
    assert cands[0].expected_value == "166.00"


# ---------------------------------------------------------------- report

def test_report_renders_queue_reasons_and_rate(session):
    doc = _in_review_doc(session)
    html_out = report.render(session)
    assert f"doc {doc.id}" in html_out
    assert "below_floor:total" in html_out
    assert "auto-approve rate: 0%" in html_out


def test_report_escapes_hostile_document_content(session):
    hostile = "Vendor: <script>alert(1)</script>\nTotal: 150.00"
    _in_review_doc(session, text=hostile, fields=[
        {"name": "vendor", "value": "<script>alert(1)</script>",
         "evidence": "<script>alert(1)</script>", "confidence": 0.9},
    ])
    html_out = report.render(session)
    assert "<script>alert(1)</script>" not in html_out       # never raw
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_out


def test_report_named_empty_states(session):
    html_out = report.render(session)
    assert "no routed documents yet" in html_out    # empty denominator reported, not faked
    assert "review queue is empty" in html_out


def test_evidence_excerpt_shows_quote_in_context(session):
    text = ("x" * 100) + "Total: 150.00" + ("y" * 100)
    ex = report.evidence_excerpt(text, "Total: 150.00")
    assert "Total: 150.00" in ex
    assert ex.startswith("…") and ex.endswith("…")
    assert len(ex) < len(text)


def test_auto_approve_rate_counts_all_routed_states(session):
    _in_review_doc(session, text="doc one\nTotal: 1")
    good = [{"name": "vendor", "value": "Acme", "evidence": None, "confidence": 0.95},
            {"name": "total", "value": "2", "confidence": 0.95}]
    doc2, _ = db.ingest_document(session, "two.txt", b"doc two\nTotal: 2")
    parse.parse_document(session, doc2)
    extract.extract_document(session, doc2, lambda t, f: json.dumps({"fields": good}),
                             ("vendor", "total"))
    router.route_document(session, doc2, (FieldSpec("vendor"), FieldSpec("total")))
    assert doc2.status == db.AUTO_APPROVED
    rate, routed = report.auto_approve_rate(session)
    assert routed == 2 and rate == 0.5


# ---------------------------------------------------------------- CLI

def test_cli_review_report_candidates(tmp_path, capsys, session, engine, monkeypatch):
    from doc_intel import cli

    url = f"sqlite:///{tmp_path / 'cli.db'}"
    f = tmp_path / "inv.txt"
    f.write_bytes(b"Vendor: Acme\nTotal: 150.00")
    assert cli.main(["--db", url, "ingest", str(f)]) == 0
    assert cli.main(["--db", url, "parse", "1"]) == 0
    # drive extract+route against the same DB through the library (no live LLM in CLI yet)
    from sqlalchemy.orm import Session as _S

    with _S(db.get_engine(url)) as s:
        doc = s.get(db.Document, 1)
        extract.extract_document(
            s, doc,
            lambda t, fl: json.dumps({"fields": [
                {"name": "total", "value": "150.00", "confidence": 0.2}]}),
            ("total",),
        )
        router.route_document(s, doc, (FieldSpec("total", floor=0.8),))

    out_html = tmp_path / "queue.html"
    assert cli.main(["--db", url, "report", "-o", str(out_html)]) == 0
    assert "below_floor:total" in out_html.read_text(encoding="utf-8")
    assert cli.main(["--db", url, "review", "correct", "1", "total", "165.00"]) == 0
    assert cli.main(["--db", url, "review", "approve", "1"]) == 0
    assert cli.main(["--db", url, "candidates"]) == 0
    out = capsys.readouterr().out
    assert "golden candidate queued" in out and "[APPROVED]" in out and "candidate 1" in out

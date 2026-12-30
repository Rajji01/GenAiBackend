"""P1: trail store — checksum ingest, named-transition status machine, field upsert, audit."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from doc_intel import db


# ---------------------------------------------------------------- ingest

def test_ingest_creates_received_row_and_blob(session):
    doc, created = db.ingest_document(session, "a.pdf", b"hello world")
    assert created is True
    assert doc.status == db.RECEIVED
    assert db.get_blob(session, doc.id) == b"hello world"


def test_ingest_same_bytes_is_idempotent_even_with_new_name(session):
    d1, c1 = db.ingest_document(session, "a.pdf", b"same bytes")
    d2, c2 = db.ingest_document(session, "renamed.pdf", b"same bytes")
    assert c1 is True and c2 is False
    assert d1.id == d2.id  # checksum is the identity, not the filename


def test_ingest_different_bytes_is_a_new_row(session):
    d1, _ = db.ingest_document(session, "a.pdf", b"one")
    d2, _ = db.ingest_document(session, "a.pdf", b"two")
    assert d1.id != d2.id


# ---------------------------------------------------------------- status machine

def test_full_happy_path_walks_named_transitions(session):
    doc, _ = db.ingest_document(session, "a.pdf", b"x")
    db.advance(session, doc, db.PARSED)
    db.advance(session, doc, db.EXTRACTED)
    db.advance(session, doc, db.AUTO_APPROVED)
    assert doc.status == db.AUTO_APPROVED


def test_illegal_transition_raises_naming_legal_targets(session):
    doc, _ = db.ingest_document(session, "a.pdf", b"x")
    with pytest.raises(ValueError) as exc:
        db.advance(session, doc, db.APPROVED)  # RECEIVED can't jump to APPROVED
    assert "RECEIVED" in str(exc.value) and "PARSED" in str(exc.value)
    assert doc.status == db.RECEIVED  # unchanged


def test_terminal_states_are_sticky(session):
    doc, _ = db.ingest_document(session, "a.pdf", b"x")
    db.advance(session, doc, db.PARSED)
    db.advance(session, doc, db.EXTRACTED)
    db.advance(session, doc, db.IN_REVIEW)
    db.advance(session, doc, db.APPROVED)
    with pytest.raises(ValueError) as exc:
        db.advance(session, doc, db.IN_REVIEW)
    assert "terminal" in str(exc.value)


def test_parse_failed_is_a_state_with_reason_and_retry_exit(session):
    doc, _ = db.ingest_document(session, "scan.pdf", b"x")
    db.advance(session, doc, db.PARSE_FAILED, failure_reason="NoTextLayer")
    assert doc.failure_reason == "NoTextLayer"
    # the ONLY exit is back through the parse stage
    with pytest.raises(ValueError):
        db.advance(session, doc, db.EXTRACTED)
    db.advance(session, doc, db.PARSED)
    assert doc.failure_reason is None  # stale reason never lies after recovery


def test_unknown_status_rejected(session):
    doc, _ = db.ingest_document(session, "a.pdf", b"x")
    with pytest.raises(ValueError):
        db.advance(session, doc, "SHIPPED")


def test_db_check_constraint_blocks_garbage_status(session):
    with pytest.raises(IntegrityError):
        session.execute(
            text(
                "INSERT INTO documents (filename, checksum, status) "
                "VALUES ('x', 'c1', 'GARBAGE')"
            )
        )
        session.commit()
    session.rollback()


# ---------------------------------------------------------------- fields

def test_upsert_field_replaces_never_duplicates(session):
    doc, _ = db.ingest_document(session, "a.pdf", b"x")
    db.upsert_field(session, doc.id, "total", value="100", evidence="Total: 100",
                    confidence=0.9, evidence_verified=True)
    db.upsert_field(session, doc.id, "total", value="200", evidence=None,
                    confidence=0.4, flagged_reason="re-extracted")
    rows = db.list_fields(session, doc.id)
    assert len(rows) == 1
    assert rows[0].value == "200"
    assert rows[0].evidence_verified is False
    assert rows[0].flagged_reason == "re-extracted"


def test_fields_are_per_document(session):
    d1, _ = db.ingest_document(session, "a.pdf", b"one")
    d2, _ = db.ingest_document(session, "b.pdf", b"two")
    db.upsert_field(session, d1.id, "total", value="1", evidence=None, confidence=None)
    db.upsert_field(session, d2.id, "total", value="2", evidence=None, confidence=None)
    assert db.list_fields(session, d1.id)[0].value == "1"
    assert db.list_fields(session, d2.id)[0].value == "2"


# ---------------------------------------------------------------- audit

def test_review_action_records_before_and_after(session):
    doc, _ = db.ingest_document(session, "a.pdf", b"x")
    row = db.record_review(
        session, doc.id, "correct", field_name="total",
        before_value="100", after_value="150", reviewer="rajat",
    )
    assert (row.action, row.before_value, row.after_value) == ("correct", "100", "150")
    assert row.created_at is not None


def test_review_action_check_constraint(session):
    doc, _ = db.ingest_document(session, "a.pdf", b"x")
    with pytest.raises(IntegrityError):
        session.execute(
            text(
                "INSERT INTO review_actions (document_id, action, reviewer) "
                f"VALUES ({doc.id}, 'destroy', 'x')"
            )
        )
        session.commit()
    session.rollback()


# ---------------------------------------------------------------- CLI smoke

def test_cli_ingest_show_list(tmp_path, monkeypatch, capsys):
    from doc_intel import cli

    f = tmp_path / "doc.txt"
    f.write_bytes(b"cli bytes")
    url = f"sqlite:///{tmp_path / 'cli.db'}"
    assert cli.main(["--db", url, "ingest", str(f)]) == 0
    assert cli.main(["--db", url, "ingest", str(f)]) == 0  # DUP path
    assert cli.main(["--db", url, "list"]) == 0
    assert cli.main(["--db", url, "show", "1"]) == 0
    out = capsys.readouterr().out
    assert "NEW doc 1" in out and "DUP doc 1" in out and "[RECEIVED]" in out

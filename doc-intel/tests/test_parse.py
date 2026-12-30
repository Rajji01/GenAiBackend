"""P2: parse ladder — route recorded, PARSE_FAILED honesty, retry lever."""

import pytest

from doc_intel import db, parse
from .pdf_fixture import make_pdf


def _doc(session, name, content):
    doc, _ = db.ingest_document(session, name, content)
    return doc


# ---------------------------------------------------------------- rung 1: pdf

def test_born_digital_pdf_parses_and_records_route(session):
    doc = _doc(session, "invoice.pdf", make_pdf("Invoice Total: 450.00 INR"))
    parse.parse_document(session, doc)
    assert doc.status == db.PARSED
    assert doc.parse_route == "text-layer"
    assert "Invoice Total: 450.00 INR" in doc.parsed_text


def test_plain_text_file_parses(session):
    doc = _doc(session, "note.txt", "Account: 123\nTotal: 99".encode())
    parse.parse_document(session, doc)
    assert doc.status == db.PARSED
    assert "Account: 123" in doc.parsed_text


# ---------------------------------------------------------------- honesty

def test_scan_twin_pdf_is_parse_failed_not_silent_empty(session):
    doc = _doc(session, "scan.pdf", make_pdf(None))  # opens fine, no text
    parse.parse_document(session, doc)
    assert doc.status == db.PARSE_FAILED
    assert doc.failure_reason == "NoTextLayer"
    assert doc.parsed_text is None and doc.parse_route is None


def test_binary_garbage_is_not_laundered_into_text(session):
    doc = _doc(session, "blob.bin", b"\xff\xfe\x00garbage\x9c")
    parse.parse_document(session, doc)
    assert doc.status == db.PARSE_FAILED
    assert doc.failure_reason == "UnicodeDecodeError"  # class name only


def test_oversized_text_truncated_with_visible_mark(session):
    doc = _doc(session, "big.txt", (b"a" * (parse.MAX_PARSED_CHARS + 50)))
    parse.parse_document(session, doc)
    assert doc.status == db.PARSED
    assert doc.parsed_text.endswith(parse.TRUNCATION_MARK)
    assert len(doc.parsed_text) == parse.MAX_PARSED_CHARS + len(parse.TRUNCATION_MARK)


# ---------------------------------------------------------------- the ladder

def test_ladder_descends_to_next_rung_and_records_its_route(session):
    def fake_ocr(content: bytes, filename: str) -> str:
        return "OCR SAW: total 12.00"

    doc = _doc(session, "scan.pdf", make_pdf(None))
    parse.parse_document(
        session, doc, ladder=(("text-layer", parse.extract_text_layer), ("ocr", fake_ocr))
    )
    assert doc.status == db.PARSED
    assert doc.parse_route == "ocr"  # which rung produced the text is recorded
    assert doc.parsed_text == "OCR SAW: total 12.00"


def test_retry_lever_reparse_after_parse_failed(session):
    doc = _doc(session, "scan.pdf", make_pdf(None))
    parse.parse_document(session, doc)
    assert doc.status == db.PARSE_FAILED

    def fake_ocr(content: bytes, filename: str) -> str:
        return "recovered text"

    parse.parse_document(session, doc, ladder=(("ocr", fake_ocr),))
    assert doc.status == db.PARSED
    assert doc.failure_reason is None  # stale reason cleared on recovery


def test_parse_refuses_wrong_stage(session):
    doc = _doc(session, "a.txt", b"hello")
    parse.parse_document(session, doc)
    with pytest.raises(ValueError) as exc:
        parse.parse_document(session, doc)  # already PARSED
    assert "PARSED" in str(exc.value)


# ---------------------------------------------------------------- CLI

def test_cli_parse_command(tmp_path, capsys):
    from doc_intel import cli

    f = tmp_path / "doc.txt"
    f.write_bytes(b"cli parse me")
    url = f"sqlite:///{tmp_path / 'cli.db'}"
    assert cli.main(["--db", url, "ingest", str(f)]) == 0
    assert cli.main(["--db", url, "parse", "1"]) == 0
    out = capsys.readouterr().out
    assert "PARSED" in out and "text-layer" in out

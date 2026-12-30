"""Parse ladder (P-V design decision #3).

The research finding this encodes: the parse stage dominates cost/latency and
the right path is DOCUMENT-dependent — so parsing is a cheapest-first ladder,
and which rung produced the text is RECORDED on the document (`parse_route`),
because "how was this text obtained" is the first post-mortem question.

Rungs:
  1. "text-layer" (shipped, free): pypdf text extraction for born-digital PDFs;
     plain UTF-8 decode for text files. Empty text = NoTextLayer — a scan is
     NOT silently treated as an empty document.
  2. "ocr" (SEAM, named-not-built): a callable with the same signature can be
     appended to the ladder (local Tesseract install = [Rajat]'s call; a paid
     OCR API would break the free-tier rule).
  3. "vlm" (SEAM, priced): Gemini vision parse — [Rajat]'s P7 leg.

All rungs fail => PARSE_FAILED with the LAST failure's class name (never raw
provider/library bytes). Re-parse of a PARSE_FAILED doc is the retry lever the
status machine already permits.
"""

from __future__ import annotations

from io import BytesIO
from typing import Callable, Sequence

from sqlalchemy.orm import Session

from . import db

# parsed_text cap: a pathological document must not become an unbounded row.
# Truncation is FLAGGED in the text itself (honest, walk-153 pattern).
MAX_PARSED_CHARS = 200_000
TRUNCATION_MARK = "\n[TRUNCATED by doc-intel at 200000 chars]"


class NoTextLayer(Exception):
    """PDF opened fine but carries no extractable text (likely a scan)."""


def extract_text_layer(content: bytes, filename: str) -> str:
    """Rung 1: free, exact for born-digital documents."""
    if content.startswith(b"%PDF"):
        from pypdf import PdfReader  # local import: txt-only paths never pay it

        reader = PdfReader(BytesIO(content))
        text = "\n".join((page.extract_text() or "") for page in reader.pages).strip()
    else:
        # plain-text document; NON-utf8 binary raises (strict) and the ladder
        # descends — errors="replace" would launder binary garbage into "text"
        text = content.decode("utf-8").strip()
    if not text:
        raise NoTextLayer(f"{filename}: no extractable text (scan? -> OCR/VLM rung)")
    return text


ParserFn = Callable[[bytes, str], str]
# (route_name, parser) pairs, cheapest first
DEFAULT_LADDER: tuple[tuple[str, ParserFn], ...] = (("text-layer", extract_text_layer),)

_PARSEABLE_FROM = (db.RECEIVED, db.PARSE_FAILED)


def parse_document(
    session: Session,
    doc: db.Document,
    ladder: Sequence[tuple[str, ParserFn]] = DEFAULT_LADDER,
) -> db.Document:
    """Walk the ladder; record the route; failure is a STATE with a reason."""
    if doc.status not in _PARSEABLE_FROM:
        raise ValueError(
            f"doc {doc.id} is {doc.status}; parse runs only from {_PARSEABLE_FROM}"
        )
    content = db.get_blob(session, doc.id)
    if content is None:  # custody violation — should be impossible after ingest
        db.advance(session, doc, db.PARSE_FAILED, failure_reason="MissingBlob")
        return doc

    last_reason = "EmptyLadder"
    for route, parser in ladder:
        try:
            text = parser(content, doc.filename)
        except Exception as exc:  # class name only, never library bytes
            last_reason = type(exc).__name__
            continue
        if len(text) > MAX_PARSED_CHARS:
            text = text[:MAX_PARSED_CHARS] + TRUNCATION_MARK
        doc.parse_route = route
        doc.parsed_text = text
        db.advance(session, doc, db.PARSED)
        return doc

    doc.parse_route = None
    doc.parsed_text = None
    db.advance(session, doc, db.PARSE_FAILED, failure_reason=last_reason)
    return doc

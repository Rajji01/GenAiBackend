"""EvalOps bridge — doc-intel is EvalOps customer #4 (P-V design decision #6).

Runs inside the evalops venv (`uv run --project ../evalops evalops gate ...`),
so this file imports doc_intel via a sys.path insert and uses NOTHING beyond
the two libraries. Every case gets a FRESH in-memory pipeline (golden
determinism — no cross-case state).

Two contracts are pinned:
- routing_task: the router's verdict for a document (auto_approved /
  in_review:<first reason kind>) — floors are config, and this gate is what
  makes changing a floor without re-proving it CI-blocking.
- evidence_task: the extract-stage lie-detector arithmetic (verified /
  fabricated with the capped confidence / missing).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from sqlalchemy.orm import Session  # noqa: E402  (evalops venv has sqlalchemy)

from doc_intel import db, extract, parse, router  # noqa: E402
from doc_intel.router import FieldSpec  # noqa: E402

SPECS = (FieldSpec("vendor", floor=0.7), FieldSpec("total", floor=0.8))
RULES = (router.totals_rule("total", ("item_a", "item_b")),)
FIELD_NAMES = ("vendor", "total", "item_a", "item_b")


def _fresh_doc(text: str, proposed_fields: list[dict]) -> tuple[Session, db.Document]:
    engine = db.get_engine("sqlite:///:memory:")
    session = Session(engine)
    doc, _ = db.ingest_document(session, "golden.txt", text.encode())
    parse.parse_document(session, doc)
    extract.extract_document(
        session, doc,
        lambda t, f: json.dumps({"fields": proposed_fields}),
        FIELD_NAMES,
    )
    return session, doc


def routing_task(case_input: dict) -> str:
    """-> 'auto_approved' | 'in_review:<kind of the FIRST named reason>'"""
    session, doc = _fresh_doc(case_input["text"], case_input["fields"])
    if doc.status != db.EXTRACTED:
        return f"extract_failed:{doc.failure_reason}"
    router.route_document(session, doc, SPECS, rules=RULES)
    if doc.status == db.AUTO_APPROVED:
        return "auto_approved"
    first = router.review_reasons(doc)[0]
    return "in_review:" + first.split(":")[0]


def evidence_task(case_input: dict) -> str:
    """-> 'verified:<conf>' | 'fabricated:<capped conf>' | 'missing:<conf>'"""
    session, doc = _fresh_doc(case_input["text"], case_input["fields"])
    row = db.list_fields(session, doc.id)[0]
    if row.evidence_verified:
        return f"verified:{row.confidence}"
    if row.flagged_reason == "fabricated_evidence":
        return f"fabricated:{row.confidence}"
    return f"missing:{row.confidence}"

"""Human review verbs (P-V design decision #7): approve / correct / reject.

Every verb writes an audit row (who/when/before/after). A CORRECTION is the
valuable one: it both fixes the field AND queues a golden candidate
(input = parsed_text, expected = the human's value) — the dataset the P6
EvalOps gates run on is MINED from review, not invented.

Review verbs run only on IN_REVIEW documents — the status machine refuses
everything else, so "reviewing" an auto-approved document is structurally
impossible rather than discouraged.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import db


def _require_in_review(doc: db.Document) -> None:
    if doc.status != db.IN_REVIEW:
        raise ValueError(f"doc {doc.id} is {doc.status}; review verbs run only on IN_REVIEW")


def approve_document(session: Session, doc: db.Document, reviewer: str = "local") -> db.Document:
    _require_in_review(doc)
    db.advance(session, doc, db.APPROVED)
    db.record_review(session, doc.id, "approve", reviewer=reviewer)
    return doc


def reject_document(
    session: Session, doc: db.Document, reviewer: str = "local", reason: str | None = None
) -> db.Document:
    _require_in_review(doc)
    db.advance(session, doc, db.REJECTED)
    db.record_review(session, doc.id, "reject", after_value=reason, reviewer=reviewer)
    return doc


def correct_field(
    session: Session,
    doc: db.Document,
    field_name: str,
    new_value: str | None,
    reviewer: str = "local",
) -> db.ExtractedField:
    """Fix a field with the human's value AND queue it as a golden candidate."""
    _require_in_review(doc)
    rows = {f.name: f for f in db.list_fields(session, doc.id)}
    before = rows[field_name].value if field_name in rows else None

    row = db.upsert_field(
        session,
        doc.id,
        field_name,
        value=new_value,
        evidence=None,            # the old quote justified the OLD value
        confidence=1.0,           # human word = certainty, by definition
        evidence_verified=False,
        flagged_reason="human_corrected",
    )
    db.record_review(
        session, doc.id, "correct", field_name=field_name,
        before_value=before, after_value=new_value, reviewer=reviewer,
    )

    # latest human word wins on re-correction (UNIQUE(doc, field))
    cand = session.execute(
        select(db.GoldenCandidate).where(
            db.GoldenCandidate.document_id == doc.id,
            db.GoldenCandidate.field_name == field_name,
        )
    ).scalar_one_or_none()
    if cand is None:
        cand = db.GoldenCandidate(document_id=doc.id, field_name=field_name)
        session.add(cand)
    cand.expected_value = new_value
    session.commit()
    return row


def list_candidates(session: Session) -> list[db.GoldenCandidate]:
    return list(
        session.execute(
            select(db.GoldenCandidate).order_by(db.GoldenCandidate.id)
        ).scalars()
    )

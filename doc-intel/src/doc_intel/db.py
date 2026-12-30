"""Trail store for the document pipeline (P-V design decisions #2, #4, #7).

Design notes that live in code:
- The document ROW is the truth; every stage transition goes through `advance()`
  (named transitions only — an illegal move raises naming the legal targets).
- Raw bytes live in their OWN table (`document_blobs`), separate from derived
  text on the document row: the raw store is the replay lever (re-parse /
  re-extract without re-upload).
- Ingest is idempotent by content checksum: same bytes twice = the same row,
  whatever the filename says.
- PARSE_FAILED / EXTRACT_FAILED are STATES with a recorded reason, not
  exceptions — and each has exactly one exit: back through its stage (the
  retry lever), never a silent skip forward.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import os

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    select,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.pool import StaticPool

# ---------------------------------------------------------------- statuses

RECEIVED = "RECEIVED"
PARSED = "PARSED"
PARSE_FAILED = "PARSE_FAILED"
EXTRACTED = "EXTRACTED"
EXTRACT_FAILED = "EXTRACT_FAILED"
AUTO_APPROVED = "AUTO_APPROVED"
IN_REVIEW = "IN_REVIEW"
APPROVED = "APPROVED"
REJECTED = "REJECTED"

ALL_STATUSES = (
    RECEIVED, PARSED, PARSE_FAILED, EXTRACTED, EXTRACT_FAILED,
    AUTO_APPROVED, IN_REVIEW, APPROVED, REJECTED,
)

# Named transitions. Keys = from-status, values = legal to-statuses.
# AUTO_APPROVED / APPROVED / REJECTED are terminal (empty exits).
TRANSITIONS: dict[str, tuple[str, ...]] = {
    RECEIVED: (PARSED, PARSE_FAILED),
    PARSED: (EXTRACTED, EXTRACT_FAILED),
    PARSE_FAILED: (PARSED,),          # retry lever: re-parse only
    EXTRACTED: (AUTO_APPROVED, IN_REVIEW),
    EXTRACT_FAILED: (EXTRACTED,),     # retry lever: re-extract only
    IN_REVIEW: (APPROVED, REJECTED),
    AUTO_APPROVED: (),
    APPROVED: (),
    REJECTED: (),
}


class Base(DeclarativeBase):
    pass


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "status IN ({})".format(",".join(f"'{s}'" for s in ALL_STATUSES)),
            name="ck_documents_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    checksum: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(String(20), default=RECEIVED)
    # which parse rung produced parsed_text ("text-layer" | "ocr" | "vlm")
    parse_route: Mapped[str | None] = mapped_column(String(20), default=None)
    parsed_text: Mapped[str | None] = mapped_column(Text, default=None)
    # named reason for *_FAILED states (class name / short cause, never raw provider bytes)
    failure_reason: Mapped[str | None] = mapped_column(String(256), default=None)
    # JSON list of named routing failures when status hit IN_REVIEW (router.py)
    review_reasons: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime, default=lambda: dt.datetime.now(dt.timezone.utc)
    )


class DocumentBlob(Base):
    """Raw bytes, separate from the derived row — the replay lever."""

    __tablename__ = "document_blobs"

    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    content: Mapped[bytes] = mapped_column(LargeBinary)


class ExtractedField(Base):
    __tablename__ = "extracted_fields"
    __table_args__ = (UniqueConstraint("document_id", "name", name="uq_fields_doc_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(64))
    value: Mapped[str | None] = mapped_column(Text, default=None)
    evidence: Mapped[str | None] = mapped_column(Text, default=None)
    confidence: Mapped[float | None] = mapped_column(Float, default=None)
    # set by CODE (evidence verification), never by the model
    evidence_verified: Mapped[bool] = mapped_column(default=False)
    flagged_reason: Mapped[str | None] = mapped_column(String(128), default=None)


class ReviewAction(Base):
    """Audit row for every review decision: who/when/before/after."""

    __tablename__ = "review_actions"
    __table_args__ = (
        CheckConstraint(
            "action IN ('approve','correct','reject')", name="ck_review_action"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    field_name: Mapped[str | None] = mapped_column(String(64), default=None)
    action: Mapped[str] = mapped_column(String(10))
    before_value: Mapped[str | None] = mapped_column(Text, default=None)
    after_value: Mapped[str | None] = mapped_column(Text, default=None)
    reviewer: Mapped[str] = mapped_column(String(64), default="local")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime, default=lambda: dt.datetime.now(dt.timezone.utc)
    )


class GoldenCandidate(Base):
    """A human CORRECTION, queued as a future eval golden (design decision #7).

    input = the document's parsed_text, expected = the human's value. One row
    per (document, field): a re-correction updates the expected value — the
    latest human word wins.
    """

    __tablename__ = "golden_candidates"
    __table_args__ = (
        UniqueConstraint("document_id", "field_name", name="uq_candidate_doc_field"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    field_name: Mapped[str] = mapped_column(String(64))
    expected_value: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime, default=lambda: dt.datetime.now(dt.timezone.utc)
    )


# ---------------------------------------------------------------- engine

def get_engine(url: str | None = None):
    url = url or os.environ.get("DOCINTEL_DATABASE_URL", "sqlite:///docintel.db")
    kwargs: dict = {}
    if url.endswith(":memory:"):
        # one shared in-memory DB across sessions (house StaticPool fix)
        kwargs = {"connect_args": {"check_same_thread": False}, "poolclass": StaticPool}
    engine = create_engine(url, **kwargs)
    Base.metadata.create_all(engine)
    return engine


# ---------------------------------------------------------------- operations

def ingest_document(session: Session, filename: str, content: bytes) -> tuple[Document, bool]:
    """Checksum-idempotent ingest: same bytes = same row, whatever the name.

    Returns (document, created).
    """
    checksum = hashlib.sha256(content).hexdigest()
    existing = session.execute(
        select(Document).where(Document.checksum == checksum)
    ).scalar_one_or_none()
    if existing is not None:
        return existing, False
    doc = Document(filename=filename, checksum=checksum, status=RECEIVED)
    session.add(doc)
    session.flush()  # doc.id
    session.add(DocumentBlob(document_id=doc.id, content=content))
    session.commit()
    return doc, True


def get_blob(session: Session, document_id: int) -> bytes | None:
    row = session.get(DocumentBlob, document_id)
    return None if row is None else row.content


def advance(
    session: Session,
    doc: Document,
    to_status: str,
    *,
    failure_reason: str | None = None,
) -> Document:
    """The ONLY way a document changes status. Illegal moves raise, naming
    the legal targets (actionable refusal, house rule)."""
    if to_status not in ALL_STATUSES:
        raise ValueError(f"unknown status {to_status!r}; statuses: {ALL_STATUSES}")
    legal = TRANSITIONS[doc.status]
    if to_status not in legal:
        raise ValueError(
            f"illegal transition {doc.status} -> {to_status}; "
            f"legal from {doc.status}: {legal or '(terminal)'}"
        )
    doc.status = to_status
    # reason belongs to failed states; clear it on recovery so stale reasons never lie
    doc.failure_reason = failure_reason[:256] if failure_reason else None
    session.commit()
    return doc


def upsert_field(
    session: Session,
    document_id: int,
    name: str,
    *,
    value: str | None,
    evidence: str | None,
    confidence: float | None,
    evidence_verified: bool = False,
    flagged_reason: str | None = None,
) -> ExtractedField:
    """One row per (document, field) — a re-extraction replaces, never duplicates."""
    row = session.execute(
        select(ExtractedField).where(
            ExtractedField.document_id == document_id, ExtractedField.name == name
        )
    ).scalar_one_or_none()
    if row is None:
        row = ExtractedField(document_id=document_id, name=name)
        session.add(row)
    row.value = value
    row.evidence = evidence
    row.confidence = confidence
    row.evidence_verified = evidence_verified
    row.flagged_reason = flagged_reason
    session.commit()
    return row


def list_fields(session: Session, document_id: int) -> list[ExtractedField]:
    return list(
        session.execute(
            select(ExtractedField)
            .where(ExtractedField.document_id == document_id)
            .order_by(ExtractedField.name)
        ).scalars()
    )


def record_review(
    session: Session,
    document_id: int,
    action: str,
    *,
    field_name: str | None = None,
    before_value: str | None = None,
    after_value: str | None = None,
    reviewer: str = "local",
) -> ReviewAction:
    row = ReviewAction(
        document_id=document_id,
        field_name=field_name,
        action=action,
        before_value=before_value,
        after_value=after_value,
        reviewer=reviewer,
    )
    session.add(row)
    session.commit()
    return row

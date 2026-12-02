"""Storage: SQLite file by default, EVALOPS_DATABASE_URL flips to Postgres with
zero code change (frozen decision #6). Later phases only ADD tables."""

from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.pool import StaticPool

DEFAULT_DB_FILE = "evalops.db"


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Dataset(Base):
    __tablename__ = "datasets"
    __table_args__ = (UniqueConstraint("name", "checksum", name="uq_dataset_name_checksum"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    checksum: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (
        UniqueConstraint("dataset_id", "case_key", name="uq_case_dataset_key"),
        CheckConstraint("provenance IN ('authored','mined')", name="ck_case_provenance"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id"), nullable=False)
    case_key: Mapped[str] = mapped_column(Text, nullable=False)
    input_json: Mapped[str] = mapped_column(Text, nullable=False)
    expected_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    provenance: Mapped[str] = mapped_column(Text, nullable=False, default="authored")
    meta_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id"), nullable=False)
    task_name: Mapped[str] = mapped_column(Text, nullable=False)
    scorers_json: Mapped[str] = mapped_column(Text, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    summary_json: Mapped[str | None] = mapped_column(Text, nullable=True)


class Result(Base):
    __tablename__ = "results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"), nullable=False)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), nullable=False)
    output_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    scores_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class JudgeCalibration(Base):
    """One calibration run of one judge against human labels (Phase 3, additive
    table). Refused calibrations are stored too — a history of CANNOT-GATE
    verdicts is evidence, not noise. Floats are nullable because zero-judged
    runs have no agreement number (None-never-fake-0.0)."""

    __tablename__ = "judge_calibrations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    judge_name: Mapped[str] = mapped_column(Text, nullable=False)
    judge_spec: Mapped[str] = mapped_column(Text, nullable=False)
    n_labels: Mapped[int] = mapped_column(Integer, nullable=False)
    judged: Mapped[int] = mapped_column(Integer, nullable=False)
    errors_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    agreement_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    kappa: Mapped[float | None] = mapped_column(Float, nullable=True)
    tp: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tn: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fp: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fn: Mapped[int | None] = mapped_column(Integer, nullable=True)
    can_gate: Mapped[bool] = mapped_column(Boolean, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class Candidate(Base):
    """Phase 4: a mined eval-case candidate awaiting human review. Checksum on
    the INPUT so the same prod failure queues once. Rejected rows stay — "we
    saw it and said no" is evidence."""

    __tablename__ = "candidates"
    __table_args__ = (
        UniqueConstraint("checksum", name="uq_candidate_checksum"),
        CheckConstraint("status IN ('pending','promoted','rejected')", name="ck_candidate_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    checksum: Mapped[str] = mapped_column(Text, nullable=False)
    input_json: Mapped[str] = mapped_column(Text, nullable=False)
    output_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(Text, nullable=False, default="")
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending")
    dataset_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    promoted_case_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


def get_engine(url: str | None = None) -> Engine:
    url = url or os.environ.get("EVALOPS_DATABASE_URL") or f"sqlite:///{DEFAULT_DB_FILE}"
    if url.startswith("sqlite") and ":memory:" in url:
        # one shared in-memory DB across sessions (each connection would otherwise get its own)
        engine = create_engine(url, connect_args={"check_same_thread": False}, poolclass=StaticPool)
    else:
        engine = create_engine(url)
    Base.metadata.create_all(engine)
    return engine


@contextmanager
def session_scope(engine: Engine) -> Iterator[Session]:
    session = Session(engine)
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

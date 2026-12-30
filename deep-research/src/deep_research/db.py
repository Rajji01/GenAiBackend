"""The trail store — the trail IS the memory (frozen decision #2).

SQLite file by default, RESEARCH_DATABASE_URL flips to Postgres with zero code
change (EvalOps decision reused verbatim). Crash-resume = re-read these rows;
there is deliberately NO in-memory-only state anywhere in the worker.

Status columns are the locks (narration ingest_jobs pattern): v1 runs
single-process, but the column shape already supports claim-by-CAS so a later
parallel executor is a loop change, not a schema migration (walk-16 lesson).
"""

from __future__ import annotations

import hashlib
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
    create_engine,
    select,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.pool import StaticPool

DEFAULT_DB_FILE = "research.db"

RUN_STATUSES = ("planning", "running", "finalizing", "done", "failed")
TASK_STATUSES = ("pending", "running", "done", "failed")
TASK_ROLES = ("searcher", "reader")


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class ResearchRun(Base):
    """One question, end to end. The budget columns live HERE because budgets
    are run-lifetime facts (frozen decision #4): reservation is a CAS UPDATE
    against this row, never an in-memory counter."""

    __tablename__ = "research_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('planning','running','finalizing','done','failed')",
            name="ck_run_status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="planning")
    llm_calls_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    llm_call_budget: Mapped[int] = mapped_column(Integer, nullable=False)
    fetches_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    fetch_budget: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # single-writer-per-run (walk 157): the executor that CAS-claims this token
    # owns the run; a second resumer is refused unless it explicitly steals.
    # Explicit takeover over a time-lease: no clock to skew, and the takeover
    # is an audited operator DECISION, not a timeout guess.
    executor_token: Mapped[str | None] = mapped_column(Text, nullable=True)


class PlanTaskRow(Base):
    """One planned sub-agent task. role is a CLOSED set (frozen decision #3's
    enum, enforced again at the DB layer — schema Literal catches it at parse
    time, this CHECK catches any code path that skips the schema)."""

    __tablename__ = "plan_tasks"
    __table_args__ = (
        UniqueConstraint("run_id", "task_index", name="uq_task_run_index"),
        CheckConstraint("role IN ('searcher','reader')", name="ck_task_role"),
        CheckConstraint(
            "status IN ('pending','running','done','failed')", name="ck_task_status"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("research_runs.id"), nullable=False)
    task_index: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    brief: Mapped[str] = mapped_column(Text, nullable=False)
    step_budget: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending")


class AgentStep(Base):
    """One checkpointed step. action_json is written BEFORE the action executes
    (checkpoint-then-execute, P6); observation_json stays NULL until the action
    finished — a row with a NULL observation after a crash is exactly the
    'decided but may not have acted' marker resume needs."""

    __tablename__ = "agent_steps"
    __table_args__ = (UniqueConstraint("task_id", "step_index", name="uq_step_task_index"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("plan_tasks.id"), nullable=False)
    step_index: Mapped[int] = mapped_column(Integer, nullable=False)
    action_json: Mapped[str] = mapped_column(Text, nullable=False)
    observation_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class Source(Base):
    """One fetched source. checksum = sha256 of the stored content; UNIQUE per
    run so the same page fetched twice lands ONCE (checksum idempotency, the
    house pattern) — use save_source(), which absorbs the duplicate."""

    __tablename__ = "sources"
    __table_args__ = (UniqueConstraint("run_id", "checksum", name="uq_source_run_checksum"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("research_runs.id"), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False, default="")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    fetched_by_task: Mapped[int | None] = mapped_column(
        ForeignKey("plan_tasks.id"), nullable=True
    )
    checksum: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class Report(Base):
    """One synthesized report version: draft (synthesizer's claims+citations),
    verified (post code-verification — the earned-citations pass), critic
    (typed verdicts). Nullable stages = the pipeline can crash between them
    and resume knows exactly where."""

    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("research_runs.id"), nullable=False)
    draft_json: Mapped[str] = mapped_column(Text, nullable=False)
    verified_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    critic_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


def get_engine(url: str | None = None) -> Engine:
    url = url or os.environ.get("RESEARCH_DATABASE_URL") or f"sqlite:///{DEFAULT_DB_FILE}"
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


def create_run(
    session: Session, question: str, llm_call_budget: int, fetch_budget: int
) -> ResearchRun:
    run = ResearchRun(
        question=question, llm_call_budget=llm_call_budget, fetch_budget=fetch_budget
    )
    session.add(run)
    session.flush()
    return run


def content_checksum(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def save_source(
    session: Session,
    run_id: int,
    url: str,
    content: str,
    title: str = "",
    fetched_by_task: int | None = None,
) -> tuple[Source, bool]:
    """Idempotent by (run_id, content-checksum): the same page fetched twice is
    ONE source row. Returns (row, created)."""
    checksum = content_checksum(content)
    existing = session.execute(
        select(Source).where(Source.run_id == run_id, Source.checksum == checksum)
    ).scalar_one_or_none()
    if existing is not None:
        return existing, False
    row = Source(
        run_id=run_id,
        url=url,
        title=title,
        content=content,
        fetched_by_task=fetched_by_task,
        checksum=checksum,
    )
    session.add(row)
    session.flush()
    return row, True

"""Hub persistence: api_keys (hashed at rest) + per-call audit rows.

The audit table is the product's spine (P-III design decision #6): every
dispatch — allowed OR refused — lands as a row. A refused call that leaves no
trace is a security event you can't investigate."""

from __future__ import annotations

import hashlib
import os
import secrets
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator

from sqlalchemy import DateTime, Integer, Text, create_engine, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.pool import StaticPool

DEFAULT_DB_FILE = "hub.db"


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class ApiKey(Base):
    __tablename__ = "api_keys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    key_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class AuditRow(Base):
    """One row per dispatch, allowed or refused. outcome vocabulary:
    ok | refused_unknown_tool | refused_args | refused_budget | backend_error."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key_id: Mapped[int] = mapped_column(Integer, nullable=False)
    tool: Mapped[str] = mapped_column(Text, nullable=False)
    outcome: Mapped[str] = mapped_column(Text, nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


def get_engine(url: str | None = None) -> Engine:
    url = url or os.environ.get("MCP_HUB_DATABASE_URL") or f"sqlite:///{DEFAULT_DB_FILE}"
    if url.startswith("sqlite") and ":memory:" in url:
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


# -------------------------------------------------------------------- auth

def hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def create_api_key(session: Session, label: str) -> tuple[ApiKey, str]:
    """Mint a key; the RAW value is returned once and never stored."""
    raw = secrets.token_urlsafe(32)
    row = ApiKey(label=label, key_hash=hash_key(raw))
    session.add(row)
    session.flush()
    return row, raw


def verify_key(session: Session, raw: str) -> ApiKey | None:
    """Hash-then-lookup: the comparison happens on digests of fixed length,
    so lookup time doesn't leak key contents (P3's timing posture)."""
    digest = hash_key(raw)
    return session.execute(
        select(ApiKey).where(ApiKey.key_hash == digest)
    ).scalar_one_or_none()


def audit(session: Session, key_id: int, tool: str, outcome: str, detail: str = "") -> None:
    session.add(AuditRow(key_id=key_id, tool=tool, outcome=outcome, detail=detail[:500]))
    session.commit()


def audit_summary(session: Session) -> dict:
    """FREE aggregate over the audit trail: the silent-failure dashboard.

    A hub can look healthy from the outside while refusing half its calls -
    per-key refusal share makes that visible in one read. Refusal = any
    outcome starting with "refused_" (policy said no); backend_error is NOT
    a refusal (the backend was sick, not the caller) and is counted apart.
    """
    rows = session.execute(select(AuditRow.key_id, AuditRow.tool, AuditRow.outcome)).all()
    by_outcome: dict[str, int] = {}
    by_tool: dict[str, int] = {}
    per_key: dict[int, dict] = {}
    for key_id, tool, outcome in rows:
        by_outcome[outcome] = by_outcome.get(outcome, 0) + 1
        by_tool[tool] = by_tool.get(tool, 0) + 1
        k = per_key.setdefault(key_id, {"calls": 0, "refused": 0, "backend_errors": 0})
        k["calls"] += 1
        if outcome.startswith("refused_"):
            k["refused"] += 1
        elif outcome == "backend_error":
            k["backend_errors"] += 1
    for k in per_key.values():
        # None, not 0.0, when there is nothing to rate (house rule: never fake a number).
        k["refusal_rate"] = round(k["refused"] / k["calls"], 4) if k["calls"] else None
    return {
        "total": len(rows),
        "by_outcome": by_outcome,
        "by_tool": by_tool,
        "per_key": per_key,
    }

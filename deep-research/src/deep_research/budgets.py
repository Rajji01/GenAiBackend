"""Run-lifetime budgets, enforced as CAS UPDATEs (frozen decision #4).

The reservation pattern is P6's reserve_llm_call lifted: ONE atomic UPDATE
whose WHERE clause is the budget check — used < budget. rowcount 1 = reserved,
rowcount 0 = refused BEFORE any provider/network spend. The reservation COMMITS
immediately: a reservation that isn't durable isn't a checkpoint (crash after
reserve, before spend, costs one budget unit — the safe direction; the
opposite order could spend with no record).

Exhaustion is never an error to the caller: a False here forces
finalize-with-what-exists, it never raises.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session


def _reserve(session: Session, run_id: int, used_col: str, budget_col: str) -> bool:
    result = session.execute(
        text(
            f"UPDATE research_runs SET {used_col} = {used_col} + 1 "
            f"WHERE id = :id AND {used_col} < {budget_col}"
        ),
        {"id": run_id},
    )
    session.commit()
    return result.rowcount == 1


def reserve_llm_call(session: Session, run_id: int) -> bool:
    """True = one LLM call reserved; False = lifetime budget exhausted,
    refuse BEFORE provider spend."""
    return _reserve(session, run_id, "llm_calls_used", "llm_call_budget")


def reserve_fetch(session: Session, run_id: int) -> bool:
    """True = one source fetch reserved; False = fetch budget exhausted."""
    return _reserve(session, run_id, "fetches_used", "fetch_budget")

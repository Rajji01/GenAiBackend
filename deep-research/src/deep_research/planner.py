"""The planner — one LLM call that must produce a typed Plan (frozen decision #3).

The LLM is an injectable callable `llm(prompt) -> str` (the EvalOps judge seam:
this module never imports a provider SDK). Every way the call can go wrong —
budget refused, provider exploded, junk JSON, schema violation, empty plan —
lands on the SAME safe default: fallback_plan(), one searcher task on the raw
question. Planning can degrade; it can never free-text or crash the run.

plan_run() is idempotent: a resumed run that already has plan_tasks rows gets
them back with ZERO additional LLM spend (re-planning on resume would both
burn budget and orphan the old tasks' trail).
"""

from __future__ import annotations

import json
import logging
from typing import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from .budgets import reserve_llm_call
from .db import PlanTaskRow, ResearchRun
from .schemas import MAX_TASKS, Plan, fallback_plan

logger = logging.getLogger(__name__)

LLM = Callable[[str], str]

PLANNER_PROMPT = """You are the planning stage of a research worker.
Break the research question below into at most {max_tasks} specialist tasks.

Each task is one of two roles:
- "searcher": finds relevant sources for one angle of the question
- "reader": reads and extracts findings from sources on one angle

Respond with ONLY a JSON object, no prose:
{{"tasks": [{{"role": "searcher", "brief": "<what this task should find out>", "step_budget": 4}}]}}

Research question:
{question}
"""


def _ask_planner(llm: LLM, question: str) -> Plan | None:
    """One attempt; None = use the fallback. Every failure class logged with
    its reason so a weak planner is visible in the trail, never silent."""
    try:
        raw = llm(PLANNER_PROMPT.format(max_tasks=MAX_TASKS, question=question))
    except Exception as exc:
        logger.warning("planner llm failed cls=%s - falling back", type(exc).__name__)
        return None
    try:
        payload = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        logger.warning("planner returned non-json - falling back")
        return None
    try:
        return Plan.model_validate(payload)
    except Exception:
        logger.warning("planner json failed schema validation - falling back")
        return None


def plan_run(session: Session, run_id: int, llm: LLM) -> list[PlanTaskRow]:
    """Produce (or re-read) the run's plan as persisted rows.

    Order of operations is the budget story: existing rows FIRST (resume =
    zero spend), budget reservation SECOND (refused = fallback, zero spend),
    LLM call LAST."""
    existing = (
        session.execute(
            select(PlanTaskRow)
            .where(PlanTaskRow.run_id == run_id)
            .order_by(PlanTaskRow.task_index)
        )
        .scalars()
        .all()
    )
    if existing:
        return list(existing)

    if not reserve_llm_call(session, run_id):
        plan = fallback_plan(_question(session, run_id))
        logger.warning("planner budget refused - using fallback plan")
    else:
        plan = _ask_planner(llm, _question(session, run_id)) or fallback_plan(
            _question(session, run_id)
        )

    rows = [
        PlanTaskRow(
            run_id=run_id,
            task_index=i,
            role=task.role,
            brief=task.brief,
            step_budget=task.step_budget,
        )
        for i, task in enumerate(plan.tasks)
    ]
    session.add_all(rows)
    run = session.get(ResearchRun, run_id)
    run.status = "running"
    session.commit()
    return rows


def _question(session: Session, run_id: int) -> str:
    return session.get(ResearchRun, run_id).question

"""Trajectory eval — CODE-graded metrics over a finished run's trail (walk 193).

The Jan-2026 Anthropic framing ("Demystifying evals for AI agents") splits agent
evals into three grader types — code, model, human — and two jobs: REGRESSION
("did the invariants hold on this run") vs CAPABILITY ("how well did it do").
This module is the code-grader half, and it deliberately grades the TRAIL, not
the transcript: the trail is the memory (P-II decision #2), so the trail is also
the evidence an eval can trust — nothing here re-asks the model anything.

Design rules:
- **Pure reads, zero LLM, zero network.** Grading a run costs nothing, so it can
  run on every run ever stored (`--db research.db`), not a sampled few.
- **Regression metrics GATE, capability metrics REPORT.** Structural invariants
  (budgets respected, checkpoint discipline, clean finish) must be perfect —
  a violation means the cage broke, exit 1. Quality numbers (citation yield,
  source utilization, step efficiency) are capability observations: they need a
  baseline before they can gate, so faking a threshold would be a lie. They ship
  as numbers, trend-watchable, un-gated — the same posture as /ops/shadow's
  agreement rate.
- **None, never fake 0.0** (W123/W133 rule): a run with no report has
  citation_yield None — "unjudgeable" and "judged zero" are different facts.

Deliberately NOT here (§3-7): a model-graded rubric over report prose (that is
faithfulness-judge territory, priced + calibration-gated — narration walk 10
already holds that pattern); human grading (that is the review loop's job).
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from .db import AgentStep, PlanTaskRow, Report, ResearchRun, Source

# Verdict vocabulary for the structural (gate) half.
PASS = "pass"
FAIL = "fail"


def grade_trajectory(
    run: ResearchRun,
    tasks: list[PlanTaskRow],
    steps: list[AgentStep],
    sources: list[Source],
    report: Report | None,
) -> dict[str, Any]:
    """Grade one run's trail. Pure function over loaded rows — the test/golden seam."""
    checks: dict[str, str] = {}

    # --- regression graders (structural invariants; any FAIL = the cage broke) ---
    checks["finished_clean"] = (
        PASS if run.status == "done" and run.finished_at is not None else FAIL
    )
    checks["llm_budget_respected"] = (
        PASS if run.llm_calls_used <= run.llm_call_budget else FAIL
    )
    checks["fetch_budget_respected"] = (
        PASS if run.fetches_used <= run.fetch_budget else FAIL
    )
    # Checkpoint discipline: on a finished run every checkpointed step must have
    # been executed (observation written). A NULL observation on a DONE run means
    # a step was decided, never executed, and the run closed anyway.
    dangling = [s for s in steps if s.observation_json is None]
    checks["checkpoint_complete"] = (
        PASS if run.status != "done" or not dangling else FAIL
    )
    # Per-task step budgets: the executor forces an end at step_budget; more rows
    # than budget for a task means the forcing logic regressed.
    budget_by_task = {t.id: t.step_budget for t in tasks}
    step_counts: dict[int, int] = {}
    for s in steps:
        step_counts[s.task_id] = step_counts.get(s.task_id, 0) + 1
    over = [
        tid
        for tid, n in step_counts.items()
        if tid in budget_by_task and n > budget_by_task[tid]
    ]
    checks["step_budgets_respected"] = PASS if not over else FAIL

    # --- capability metrics (reported, never gated here) ---
    claims: list[dict] | None = None
    verified = None
    if report is not None and report.verified_json is not None:
        verified = json.loads(report.verified_json)
        claims = verified.get("claims", [])

    if claims is None:
        citation_yield = None
        unverified_rate = None
        dropped_citations = None
        cited_source_ids: set[int] = set()
    elif not claims:
        # A real report with zero claims (no-evidence degrade) IS judged: yield 0.
        citation_yield = 0.0
        unverified_rate = None
        dropped_citations = verified.get("dropped_citations", 0)
        cited_source_ids = set()
    else:
        supported = [c for c in claims if not c.get("unverified")]
        citation_yield = round(len(supported) / len(claims), 4)
        unverified_rate = round(1.0 - len(supported) / len(claims), 4)
        dropped_citations = verified.get("dropped_citations", 0)
        cited_source_ids = {
            cit["source_id"] for c in claims for cit in c.get("citations", [])
        }

    # Source utilization: of the pages the run PAID to fetch, how many fed a
    # verified citation? Low = the searcher wandered; None if nothing fetched.
    source_utilization = (
        round(len({s.id for s in sources} & cited_source_ids) / len(sources), 4)
        if sources
        else None
    )

    # Step efficiency: steps actually spent / steps budgeted across tasks that ran.
    budgeted = sum(budget_by_task.get(tid, 0) for tid in step_counts)
    step_efficiency = (
        round(sum(step_counts.values()) / budgeted, 4) if budgeted else None
    )

    conflict_scan = None
    if report is not None and report.critic_json is not None:
        conflict_scan = json.loads(report.critic_json).get("conflict_scan")

    return {
        "run_id": run.id,
        "question": run.question,
        "checks": checks,
        "gate": PASS if all(v == PASS for v in checks.values()) else FAIL,
        "metrics": {
            "llm_calls": f"{run.llm_calls_used}/{run.llm_call_budget}",
            "fetches": f"{run.fetches_used}/{run.fetch_budget}",
            "tasks": len(tasks),
            "steps": sum(step_counts.values()),
            "step_efficiency": step_efficiency,
            "claims": len(claims) if claims is not None else None,
            "citation_yield": citation_yield,
            "unverified_rate": unverified_rate,
            "dropped_citations": dropped_citations,
            "sources_fetched": len(sources),
            "source_utilization": source_utilization,
            "conflict_scan": conflict_scan,
        },
    }


def grade_run(session: Session, run_id: int) -> dict[str, Any] | None:
    """Load one run's rows and grade them. None if the run doesn't exist."""
    run = session.get(ResearchRun, run_id)
    if run is None:
        return None
    tasks = (
        session.query(PlanTaskRow)
        .filter(PlanTaskRow.run_id == run_id)
        .order_by(PlanTaskRow.task_index)
        .all()
    )
    task_ids = [t.id for t in tasks]
    steps = (
        session.query(AgentStep).filter(AgentStep.task_id.in_(task_ids)).all()
        if task_ids
        else []
    )
    sources = session.query(Source).filter(Source.run_id == run_id).all()
    report = session.query(Report).filter(Report.run_id == run_id).one_or_none()
    return grade_trajectory(run, tasks, steps, sources, report)


def aggregate(graded: list[dict[str, Any]]) -> dict[str, Any]:
    """Roll graded runs into one harness verdict. Gate = every run's gate PASS."""
    yields = [
        g["metrics"]["citation_yield"]
        for g in graded
        if g["metrics"]["citation_yield"] is not None
    ]
    return {
        "runs": len(graded),
        "gate": PASS if graded and all(g["gate"] == PASS for g in graded) else FAIL,
        "failed_runs": [g["run_id"] for g in graded if g["gate"] == FAIL],
        "mean_citation_yield": round(sum(yields) / len(yields), 4) if yields else None,
    }

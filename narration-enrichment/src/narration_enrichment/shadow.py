"""
Walk 39 — shadow-mode model evaluation (the safe model-rollout primitive).

The FDE question this answers: "we want to move the customer to a newer /
cheaper model — how do we know it won't quietly get worse on THEIR
traffic?" Offline evals (P3/P6) grade a model on a golden set; a shadow
grades the CANDIDATE on live production inputs, with zero user exposure:

  1. The primary model serves the request exactly as before — the user's
     response is byte-identical whether the shadow is on or off.
  2. After the response is sent (FastAPI BackgroundTasks), the candidate
     model is called with the SAME prompt inputs (same redacted
     narration, same retrieval context, same policy block) — a different
     context would confound the comparison.
  3. The candidate's answer is never served. It lands in `shadow_runs`
     next to the primary's, with an agreement verdict; `GET /ops/shadow`
     rolls today's rows into the number a rollout decision reads.

Blast-radius invariants (each pinned by a test):
  - A shadow failure is invisible to the user: run_shadow never raises,
    and it never touches the circuit breaker — an EXPERIMENT must not be
    able to degrade production posture. (The primary's own success just
    proved the provider alive; that's the only gate a shadow needs.)
  - The shadow bypasses the user rate limiter (an experiment must not
    eat user quota slots) and carries its OWN daily cap instead —
    SHADOW_DAILY_CAP, checked against today's shadow_runs rows.
  - Sampling is deterministic (hash of the narration): the same input
    always lands on the same side of the experiment, so results are
    reproducible and nothing needs a stored assignment table.
  - Only the single /enrich path shadows. Batch is bulk re-processing —
    shadowing it would burn the whole cap on one upload; the interactive
    path is the traffic a rollout decision cares about.
  - Shadow telemetry rides the normal `llm_calls` pipeline under its own
    surface ("shadow"), so experiment spend shows up in /ops/llm
    separately from production spend, never mixed into it.
"""

from __future__ import annotations

import hashlib
import logging

from sqlalchemy.orm import Session

from narration_enrichment.config import get_settings
from narration_enrichment.models import TransactionEnrichment

logger = logging.getLogger(__name__)


def _sampled(narration: str, percent: float) -> bool:
    """Deterministic bucket in [0, 100): sticky per narration, no RNG,
    no stored assignment. percent=0 shadows nothing, 100 everything."""
    bucket = int(hashlib.sha256(narration.encode("utf-8")).hexdigest()[:8], 16) % 100
    return bucket < percent


def should_shadow(db: Session, narration: str) -> bool:
    """Every reason to NOT run the experiment, cheapest first. Called on
    the request path (before the task is scheduled), so it must stay
    cheap: three setting reads, one hash, one COUNT."""
    settings = get_settings()
    if not settings.shadow_model:
        return False

    from narration_enrichment import model_router

    if settings.shadow_model == model_router.model_for("enrich"):
        # Shadowing the primary with itself measures nothing and
        # doubles spend — refuse the misconfiguration silently.
        return False
    if not _sampled(narration, settings.shadow_sample_percent):
        return False

    from narration_enrichment.db import count_shadow_runs_today

    if count_shadow_runs_today(db) >= settings.shadow_daily_cap:
        logger.debug("shadow_daily_cap_reached cap=%d", settings.shadow_daily_cap)
        return False
    return True


def run_shadow(
    narration: str,
    context: str | None,
    policy_context: str | None,
    primary: TransactionEnrichment,
) -> None:
    """The experiment body. Runs post-response via BackgroundTasks, so
    the request's DB session is gone — it writes through its own short
    session (the telemetry.py pattern). NEVER raises: a candidate
    model's crash is a recorded result, not a production incident."""
    from narration_enrichment import model_router, service

    settings = get_settings()
    from narration_enrichment.db import SessionLocal, ShadowRun

    row = ShadowRun(
        narration=narration,
        primary_model=model_router.model_for("enrich"),
        shadow_model=settings.shadow_model,
        primary_category=primary.category,
        primary_transaction_type=primary.transaction_type,
        primary_confidence=primary.confidence,
        outcome="ok",
    )
    try:
        # The same _call_llm the primary used: same prompt template,
        # same tenacity whitelist, same telemetry wrapper — only the
        # model and the telemetry surface differ. Deliberately NOT
        # enrich_narration: that would re-gate the breaker and re-feed
        # it with the experiment's outcomes.
        result = service._call_llm(
            narration,
            context,
            policy_context,
            model=settings.shadow_model,
            surface="shadow",
        )
        row.shadow_category = result.category
        row.shadow_transaction_type = result.transaction_type
        row.shadow_confidence = result.confidence
        row.agreed = (
            result.category == primary.category
            and result.transaction_type == primary.transaction_type
        )
        if not row.agreed:
            logger.info(
                "shadow_disagreement primary=%s/%s shadow=%s/%s",
                primary.category, primary.transaction_type,
                result.category, result.transaction_type,
            )
    except Exception as exc:  # noqa: BLE001 - an experiment never escalates
        row.outcome = "error"
        row.error = type(exc).__name__  # class name only — never the raw message
        logger.warning("shadow_call_failed error=%s", row.error)

    try:
        db = SessionLocal()
        try:
            db.add(row)
            db.commit()
        finally:
            db.close()
    except Exception as exc:  # noqa: BLE001 - observability never fails anything
        logger.warning("shadow_persist_failed error=%s", exc)

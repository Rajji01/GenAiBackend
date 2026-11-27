"""
P4 Day 3 — the Worker half of the split.

Run:  uv run python -m narration_enrichment.worker

A separate PROCESS from the API (`uvicorn narration_enrichment.main:app`)
— that separation is the whole point: embedding work that takes minutes
at the live-measured 5/min quota must not share a lifecycle (or an event
loop, or a deploy) with the request path. The two halves meet only at
the DB (source of truth) and the queue (delivery hints). P4_DESIGN.md §2.

The loop's contract per message, in order:

1. **Claim by CAS** — `claim_ingest_job` flips QUEUED|FAILED →
   PROCESSING in one UPDATE and increments `attempts`. Zero rows
   matched means someone else already handled this job (a redelivered
   duplicate, or a sweep raced us): ack the message and drop. This is
   the idempotent-consumer dedup; the worker never checks "have I seen
   this message" — it checks "is this JOB still claimable."
2. **Do the work** by calling the SAME `policy_ingest.ingest` the sync
   route uses — chunk → embed per chunk → atomic upsert. No second
   ingest implementation to drift out of sync; the async pipeline is a
   different *delivery* of the same operation, not a different
   operation. Its checksum fast-path also makes a re-run of an
   already-applied job converge to "unchanged" (idempotency layer 3).
3. **Record the outcome** — DONE on success; on failure the transient
   whitelist decides (P4_DESIGN.md §7):
     - APIError 429/503/504 or an httpx timeout → FAILED while
       attempts < max (the Day-5 sweep re-enqueues it), DEAD at max.
     - Everything else — ValueError (empty content), any other
       APIError code, any unexpected exception — → DEAD immediately.
       Retryable is an explicit list, never a default (ticketing Bug-5
       thinking): retrying a deterministic failure is quota arson.
4. **Ack the message** in every path. The queue's job ended at
   delivery; what happened to the JOB is recorded on the row, and
   FAILED-retry wake-ups are the sweep's to send, not this message's
   to carry.
"""

import logging
import signal
import threading
import time
from datetime import datetime, timezone

import httpx
from google.genai.errors import APIError
from sqlalchemy.orm import Session

from narration_enrichment import rag
from narration_enrichment.config import get_settings
from narration_enrichment.db import (
    JOB_DEAD,
    JOB_DONE,
    JOB_FAILED,
    JOB_PROCESSING,
    JOB_QUEUED,
    SessionLocal,
    claim_ingest_job,
    finish_ingest_job,
    get_ingest_job,
    list_ingest_jobs_by_status,
)
from narration_enrichment.job_queue import JobQueue, QueueMessage, get_queue
from narration_enrichment.policy_ingest import EmbedFn, ingest

logger = logging.getLogger(__name__)

# The explicit transient whitelist — the same three codes the
# call-level tenacity retry in service.py fires on, because they were
# the three actually hit live (Week 2/3), not a guess.
_TRANSIENT_CODES = {429, 503, 504}


def _is_transient(exc: Exception) -> bool:
    if isinstance(exc, httpx.TimeoutException):
        return True
    if isinstance(exc, APIError) and exc.code in _TRANSIENT_CODES:
        return True
    return False


def process_one_message(
    db: Session,
    queue: JobQueue,
    message: QueueMessage,
    *,
    embed_fn: EmbedFn,
    max_attempts: int,
) -> str | None:
    """Handle one delivery end-to-end. Returns the job's resulting
    status (DONE/FAILED/DEAD), or None when the delivery was a
    duplicate/unknown and was dropped without touching any job.

    Pure function of its inputs apart from the DB + queue writes —
    the loop below and every test call exactly this.
    """
    job_id = message.job_id

    if not claim_ingest_job(db, job_id):
        # Not claimable: already PROCESSING (another delivery is live),
        # already DONE/DEAD (work finished), or the id is unknown
        # (row deleted, or a bogus message). All of them mean the same
        # thing for THIS delivery: ack and walk away.
        logger.info("worker_duplicate_or_unknown_dropped job_id=%s", job_id)
        queue.delete(message)
        return None

    job = get_ingest_job(db, job_id)

    try:
        result = ingest(
            db,
            doc_id=job.doc_id,
            title=job.title,
            content=job.content,
            embed_fn=embed_fn,
            source_uri=job.source_uri,
        )
        finish_ingest_job(db, job_id, status=JOB_DONE)
        logger.info(
            "worker_job_done job_id=%s doc_id=%s chunks=%d unchanged=%s attempts=%d",
            job_id, job.doc_id, result.chunks_ingested, result.unchanged, job.attempts,
        )
        outcome = JOB_DONE

    except Exception as exc:  # noqa: BLE001 - every outcome becomes row state, never a crash
        error = f"{type(exc).__name__}: {exc}"
        if _is_transient(exc) and job.attempts < max_attempts:
            finish_ingest_job(db, job_id, status=JOB_FAILED, error=error)
            logger.warning(
                "worker_job_failed_retryable job_id=%s attempts=%d/%d error=%s",
                job_id, job.attempts, max_attempts, error,
            )
            outcome = JOB_FAILED
        else:
            # Transient-but-out-of-budget AND deterministic failures
            # both land here; the error text preserves which it was.
            finish_ingest_job(db, job_id, status=JOB_DEAD, error=error)
            logger.error(
                "worker_job_dead job_id=%s attempts=%d/%d error=%s",
                job_id, job.attempts, max_attempts, error,
            )
            outcome = JOB_DEAD

    queue.delete(message)
    return outcome


def run_once(
    db: Session,
    queue: JobQueue,
    *,
    embed_fn: EmbedFn,
    max_attempts: int,
    max_messages: int = 10,
) -> int:
    """Drain up to one received batch. Returns how many deliveries
    were handled (including dropped duplicates) — 0 means the queue
    was empty and the caller may sleep."""
    messages = queue.receive(max_messages=max_messages)
    for message in messages:
        process_one_message(
            db, queue, message, embed_fn=embed_fn, max_attempts=max_attempts
        )
    return len(messages)


def _as_utc(dt: datetime) -> datetime:
    """SQLite hands timestamps back naive or aware depending on how
    they were written; normalize to aware-UTC so age arithmetic never
    raises (naive vs aware subtraction is a TypeError, the worst kind
    of bug to meet only in production at 3am)."""
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def run_sweep(
    db: Session,
    queue: JobQueue,
    *,
    stale_queued_seconds: float,
    stale_processing_seconds: float,
    max_attempts: int,
    now: datetime | None = None,
    idempotency_ttl_hours: float = 0.0,
    shadow_retention_days: float = 0.0,
) -> dict[str, int]:
    """P4 Day 5 — the recovery decision tree (P4_DESIGN.md §10c), the
    Python edition of ticketing's BookingRecoveryService. Repairs the
    crash windows the happy path cannot see:

    - QUEUED older than `stale_queued_seconds` → the post-commit send
      was lost (API crashed in the window, or the queue was down) —
      re-send the hint. A duplicate hint is harmless by design: the
      claim CAS absorbs it. The cost of the sweep re-sending every
      cycle while the worker is down is a few duplicate drops on
      recovery — accepted, documented, cheaper than tracking a
      last-enqueued timestamp nothing else needs (rule 3-7).
    - PROCESSING older than `stale_processing_seconds` → the worker
      died mid-job. Mark FAILED; the next pass (below, same sweep)
      decides retry vs DEAD. The threshold must exceed the queue's
      visibility timeout or healthy slow jobs get declared dead.
    - FAILED with attempts < max → re-enqueue for another claim.
      FAILED at budget → DEAD, error preserved.

    Returns per-action counts — the worker logs them, and the Day-6
    closeout's live run reads them as evidence.
    """
    now = now or datetime.now(timezone.utc)
    actions = {
        "requeued_stale_queued": 0,
        "failed_stale_processing": 0,
        "requeued_failed": 0,
        "dead_at_budget": 0,
        "purged_idempotency_keys": 0,
        "purged_shadow_runs": 0,
    }

    # Walk 52 — the H3 idempotency-key TTL, piggybacked on the sweep the
    # worker already runs (no new scheduler, §3-7). 0 (default) = the
    # old keep-forever behavior; >0 changes replay semantics (an expired
    # key = a fresh request), which is exactly why it's opt-in.
    if idempotency_ttl_hours > 0:
        from narration_enrichment.db import purge_expired_idempotency_keys

        actions["purged_idempotency_keys"] = purge_expired_idempotency_keys(
            db, ttl_hours=idempotency_ttl_hours, now=now
        )

    # Walk 127 — shadow_runs retention, same piggyback (no new scheduler,
    # §3-7). Pure storage hygiene on an observability table (no request
    # semantics change), still opt-in: deleting experiment history is the
    # operator's call. 0 (default) = keep forever.
    if shadow_retention_days > 0:
        from narration_enrichment.db import purge_old_shadow_runs

        actions["purged_shadow_runs"] = purge_old_shadow_runs(
            db, retention_days=shadow_retention_days, now=now
        )

    for job in list_ingest_jobs_by_status(db, JOB_QUEUED):
        if (now - _as_utc(job.created_at)).total_seconds() > stale_queued_seconds:
            queue.send(job.id)
            actions["requeued_stale_queued"] += 1

    for job in list_ingest_jobs_by_status(db, JOB_PROCESSING):
        started = job.started_at or job.created_at
        if (now - _as_utc(started)).total_seconds() > stale_processing_seconds:
            finish_ingest_job(
                db, job.id, status=JOB_FAILED,
                error="stale PROCESSING: worker presumed dead mid-job",
            )
            actions["failed_stale_processing"] += 1

    # Fresh query on purpose: a job the pass above just flipped to
    # FAILED is handled in THIS sweep, not left dangling until the
    # next one.
    for job in list_ingest_jobs_by_status(db, JOB_FAILED):
        if job.attempts >= max_attempts:
            finish_ingest_job(db, job.id, status=JOB_DEAD, error=job.error)
            actions["dead_at_budget"] += 1
        else:
            queue.send(job.id)
            actions["requeued_failed"] += 1

    if any(actions.values()):
        logger.info(
            "sweep_actions requeued_stale_queued=%d failed_stale_processing=%d "
            "requeued_failed=%d dead_at_budget=%d purged_idempotency_keys=%d "
            "purged_shadow_runs=%d",
            actions["requeued_stale_queued"], actions["failed_stale_processing"],
            actions["requeued_failed"], actions["dead_at_budget"],
            actions["purged_idempotency_keys"], actions["purged_shadow_runs"],
        )
    return actions


# --- Graceful shutdown (§3-14 walk 70) ------------------------------------
#
# The drain contract: on SIGTERM/SIGINT the loop stops claiming NEW work
# and exits after the in-flight job records its outcome and acks — never
# mid-job. Why this matters even though a hard kill already self-heals
# (stale-PROCESSING -> FAILED via the sweep): the kill path BURNS an
# attempt and parks the job for up to sweep_stale_processing_seconds
# (1800s) — a routine deploy should not spend retry budget or add a
# half-hour latency cliff to whatever was mid-flight. Graceful drain is
# a cost/latency optimization on top of crash-correctness, not a
# replacement for it (the sweep stays the net).
#
# The flag is a threading.Event so the idle sleep is interruptible:
# _shutdown.wait(poll_interval) returns the instant the signal lands
# instead of finishing a full sleep (a 10s poll interval must not mean
# "up to 10s of deploy stall per replica").

_shutdown = threading.Event()


def request_shutdown(signum: int | None = None, frame: object | None = None) -> None:
    """Signal-handler shaped, but callable directly (tests, embedders)."""
    logger.info("worker_shutdown_requested signum=%s", signum)
    _shutdown.set()


def install_signal_handlers() -> None:  # pragma: no cover - process wiring
    # SIGINT = ctrl-C / compose stop fallback; SIGTERM = what K8s,
    # `docker stop`, and systemd actually send. Both mean "drain".
    signal.signal(signal.SIGINT, request_shutdown)
    try:
        signal.signal(signal.SIGTERM, request_shutdown)
    except (OSError, ValueError, AttributeError):
        # Non-main thread or an OS without SIGTERM delivery (Windows
        # delivers it only via signal.raise_); SIGINT still covers dev.
        logger.warning("worker_sigterm_handler_unavailable")


def run_forever(
    queue: JobQueue,
    *,
    embed_fn: EmbedFn,
    max_attempts: int,
    poll_interval_seconds: float,
    sweep_interval_seconds: float,
    sweep_stale_queued_seconds: float,
    sweep_stale_processing_seconds: float,
    idempotency_ttl_hours: float = 0.0,
    shadow_retention_days: float = 0.0,
    session_factory=SessionLocal,
    shutdown: threading.Event | None = None,
) -> None:
    """The worker loop, extracted from main() so the shutdown contract is
    testable with injected fakes (no signals, no subprocess)."""
    stop = shutdown if shutdown is not None else _shutdown
    last_sweep = 0.0
    while not stop.is_set():
        db = session_factory()
        try:
            if time.monotonic() - last_sweep >= sweep_interval_seconds:
                run_sweep(
                    db,
                    queue,
                    stale_queued_seconds=sweep_stale_queued_seconds,
                    stale_processing_seconds=sweep_stale_processing_seconds,
                    max_attempts=max_attempts,
                    idempotency_ttl_hours=idempotency_ttl_hours,
                    shadow_retention_days=shadow_retention_days,
                )
                last_sweep = time.monotonic()
            handled = run_once(
                db,
                queue,
                embed_fn=embed_fn,
                max_attempts=max_attempts,
            )
        finally:
            db.close()
        if handled == 0:
            # Interruptible idle wait — returns early the moment a
            # shutdown is requested.
            stop.wait(poll_interval_seconds)
    logger.info("worker_stopped reason=shutdown_requested")


def main() -> None:  # pragma: no cover - thin process wrapper over run_forever
    from narration_enrichment.service import get_raw_client

    settings = get_settings()
    raw_client = get_raw_client()

    def _embed(text: str) -> list[float]:
        return rag.embed_text(raw_client, text, task_type="RETRIEVAL_DOCUMENT")

    install_signal_handlers()
    queue = get_queue()
    logger.info("worker_started poll_interval=%ss", settings.worker_poll_interval_seconds)
    run_forever(
        queue,
        embed_fn=_embed,
        max_attempts=settings.ingest_max_attempts,
        poll_interval_seconds=settings.worker_poll_interval_seconds,
        sweep_interval_seconds=settings.sweep_interval_seconds,
        sweep_stale_queued_seconds=settings.sweep_stale_queued_seconds,
        sweep_stale_processing_seconds=settings.sweep_stale_processing_seconds,
        idempotency_ttl_hours=settings.idempotency_ttl_hours,
        shadow_retention_days=settings.shadow_retention_days,
    )


if __name__ == "__main__":  # pragma: no cover
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    main()

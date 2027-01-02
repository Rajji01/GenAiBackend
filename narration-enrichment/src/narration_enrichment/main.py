"""
FastAPI service exposing the narration-enrichment pipeline.

Run: uv run uvicorn narration_enrichment.main:app --reload
Docs: http://127.0.0.1:8000/docs (generated from the Pydantic models below,
same idea as springdoc-openapi in the Java project — free API docs from
code that already exists, not a hand-maintained spec.)
"""

import json
import logging
import queue
import threading
from pathlib import Path
from datetime import datetime as _dt, timezone as _tz

import hashlib
import re

import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from google.genai.errors import APIError
from instructor.core.exceptions import InstructorRetryException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from narration_enrichment import drift, insights, pii, prompt_registry, rag, semantic_cache, shadow
from narration_enrichment.circuit_breaker import CircuitOpenError
from narration_enrichment.config import get_settings
from narration_enrichment.load_shed import LoadShedError, enrich_shed
from narration_enrichment.correlation import (
    HEADER_NAME,
    CorrelationIdLogFilter,
    new_correlation_id,
    set_correlation_id,
)
from narration_enrichment.db import (
    JOB_DONE,
    JOB_PROCESSING,
    JOB_QUEUED,
    ApiKey,
    ChatSession,
    ChatTurn,
    append_chat_turn,
    count_ingest_backlog,
    count_ingest_jobs_by_status,
    count_records_missing_embedding,
    count_retrieval_verdicts,
    list_knowledge_gaps,
    list_records_missing_embedding,
    list_ingest_jobs_by_status,
    requeue_ingest_job,
    create_chat_session,
    create_dispute,
    create_ingest_job,
    delete_chat_session,
    delete_policy_doc,
    find_ingest_job_by_checksum,
    get_category_counts,
    get_idempotency_record,
    count_shadow_runs_today,
    list_shadow_runs_today,
    list_llm_calls_today,
    store_idempotency_record,
    sum_llm_cost_today,
    get_chat_session_owned_by,
    get_db,
    get_dispute_owned_by,
    list_agent_steps,
    list_disputes_for_key,
    get_eval_history_for_case,
    get_eval_pass_rate_by_case,
    get_ingest_job,
    get_total_and_average_confidence,
    list_chat_turns,
    list_enrichments,
    list_policy_docs,
    save_enrichment,
)
from narration_enrichment.models import Citation, TransactionEnrichment
from narration_enrichment.policy_ingest import compute_checksum, ingest as ingest_policy_doc
from narration_enrichment.rate_limiter import RateLimiter, RateLimitExceededError
from narration_enrichment import auth, chat_service, dispute_agent, job_queue, mcp_server, s3_store, token_bucket
from narration_enrichment.schemas import (
    AgentStepResponse,
    BatchEnrichRequest,
    BatchEnrichResponse,
    BatchItemResult,
    CategoryCount,
    ChatMessageRequest,
    ChatReply,
    ChatSessionHistory,
    ChatSessionResponse,
    ChatTurnResponse,
    DisputeCreateRequest,
    DisputeDetail,
    DisputeRejectRequest,
    DisputeResponse,
    EnrichmentRecordResponse,
    EvalCasePassRate,
    EvalHistoryResponse,
    EvalResultDetail,
    IngestAsyncResponse,
    DuplicateChargeSignal,
    DuplicateChargesResponse,
    InsightsDigestResponse,
    NewMerchantSignal,
    NewMerchantsResponse,
    IngestJobStatusResponse,
    KnowledgeGap,
    OpsBackfillResponse,
    OpsCacheResponse,
    OpsGapsResponse,
    OpsVersionResponse,
    OpsIngestResponse,
    OpsLlmBudget,
    OpsLlmResponse,
    OpsLlmSurfaceStats,
    OpsDriftResponse,
    OpsInputDriftResponse,
    DriftCategoryShare,
    OpsShadowResponse,
    ShadowDisagreement,
    PolicyDocSummary,
    PolicyIngestRequest,
    PolicyIngestResponse,
    RecurringInsightsResponse,
    RecurringMerchant,
    StatsResponse,
    StoppedInsightsResponse,
    StoppedRecurringMerchant,
)
from narration_enrichment.service import enrich_narration, get_raw_client

import uuid as _uuid

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(correlation_id)s] %(name)s %(message)s",
)
# Real bug, caught live: a filter attached to the ROOT LOGGER via
# addFilter() does NOT run for records from child loggers (service.py's
# logger, rag.py's logger, ...) propagating up to it — Logger.filter()
# is only invoked by the logger that originates the record, while
# propagation calls each ancestor's HANDLERS directly, bypassing the
# ancestor's own Logger.filter(). The filter has to sit on the handler
# instead, since Handler.handle() does check its own filters regardless
# of which logger the record came from. Attaching it to the logger
# looked correct, imported cleanly, and would have raised
# "KeyError: 'correlation_id'" on the very first logger.info() call
# anywhere else in the codebase — confirmed by actually triggering one.
for _handler in logging.getLogger().handlers:
    _handler.addFilter(CorrelationIdLogFilter())
logger = logging.getLogger(__name__)

app = FastAPI(title="Narration Enrichment", version="0.2.0")


@app.middleware("http")
async def correlation_id_middleware(request: Request, call_next):
    # No explicit reset/cleanup needed here, unlike the Java track's
    # MDC.remove() in a finally block: Starlette runs each request in its
    # own asyncio Task, and a ContextVar set inside one Task is invisible
    # to every other concurrently running Task — there's no shared,
    # reused thread for a value to leak across. The isolation Java has to
    # earn with a try/finally, asyncio gives for free per-Task.
    incoming = request.headers.get(HEADER_NAME)
    correlation_id = incoming if incoming else new_correlation_id()
    set_correlation_id(correlation_id)
    response = await call_next(request)
    response.headers[HEADER_NAME] = correlation_id
    return response

_settings = get_settings()
rate_limiter = RateLimiter(
    per_minute=_settings.enrich_rate_limit_per_minute,
    per_day=_settings.enrich_rate_limit_per_day,
)


# --- §3-12 Walk 1 (Job A): dirty-data intake --------------------------
#
# Customer data arrives GANDA: control characters from CSV exports,
# NBSP/tab runs from copy-paste, leading/trailing junk. Two rules:
# 1. Normalize BEFORE validating — "   \x00\x00   " is an empty
#    narration wearing a 9-character costume; length checks must see
#    the truth.
# 2. Normalize BEFORE spending — the normalized text is what reaches
#    the prompt, retrieval (hybrid tokenizer), and the batch dedup key,
#    so "UPI  /SWIGGY" and "UPI /SWIGGY" cost ONE call, not two.

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_WHITESPACE_RUNS = re.compile(r"\s+")


def normalize_narration(text: str) -> str:
    return _WHITESPACE_RUNS.sub(" ", _CONTROL_CHARS.sub(" ", text)).strip()


# The narration length contract — ONE pair of numbers for both routes.
# The single route enforces it via Field(); the batch route must mirror it
# per-item (batch items never pass through EnrichRequest), otherwise batch
# becomes a loophole: 50 × 1MB items would each reach the paid LLM.
MIN_NARRATION_CHARS = 3
MAX_NARRATION_CHARS = 500


class EnrichRequest(BaseModel):
    narration: str = Field(..., min_length=MIN_NARRATION_CHARS,
                           max_length=MAX_NARRATION_CHARS)

    @field_validator("narration", mode="before")
    @classmethod
    def _normalize(cls, value):
        # mode="before" so min_length judges the NORMALIZED text — a
        # whitespace/control-char shell fails loudly as 422 instead of
        # sneaking junk past the length gate into a paid LLM call.
        return normalize_narration(value) if isinstance(value, str) else value


def _enrich_and_persist(
    narration: str,
    db: Session,
    background_tasks: BackgroundTasks | None = None,
) -> TransactionEnrichment:
    raw_client = get_raw_client()

    # PII guardrail: mask identifiers (card/account/email/phone/PAN/UPI) BEFORE
    # anything downstream — the LLM, the embedding, the semantic cache key, the
    # persisted row, and the logs all see only redacted text. Composes with
    # normalize_narration (already run by the request validator).
    narration, pii_tags = pii.redact(narration)
    if pii_tags:
        logger.info("pii_redacted kinds=%s count=%d", sorted(set(pii_tags)), len(pii_tags))

    # ONE embedding call, TWO cosine searches (past narrations + policy
    # chunks). The embed step is the slowest thing in /enrich, so sharing
    # the query vector across both retrieval targets is the performance
    # rule that keeps P2 from doubling latency vs Week 3 RAG.
    #
    # RAG retrieval is an enhancement, not the critical path — if the
    # embed call fails (provider down, bad data), enrichment must still
    # work exactly as it did before, just without the extra context. Both
    # blocks below therefore log-and-fall-back rather than raising.
    query_embedding: list[float] | None = None
    context: str | None = None
    try:
        query_embedding = rag.embed_text(raw_client, narration, task_type="RETRIEVAL_QUERY")
    except Exception as exc:  # noqa: BLE001 - degrade, don't fail the request
        logger.warning("rag_embed_failed error=%s", exc)

    # Semantic cache (cost + latency lever): a near-identical narration we've
    # already enriched returns its stored result with NO LLM call — skipping
    # retrieval, the rate limiter, the breaker, and the generative step. Reuses
    # the query embedding just computed; degrade-not-fail inside (a miss OR an
    # error both fall through to the normal path).
    # Walk 125: the current enrich prompt version rides along on both the
    # cache lookup (an answer produced under a different/unknown template is
    # stale — editing the prompt busts the cache, exactly like a policy
    # ingest) and the saved row (so FUTURE lookups can make the same call).
    enrich_prompt_version = prompt_registry.get("enrich").version
    cached = semantic_cache.lookup(db, query_embedding, prompt_version=enrich_prompt_version)
    if cached is not None:
        cached_result, _score = cached
        logger.info("enrich_cache_hit similarity=%.4f category=%s", _score, cached_result.category)
        return cached_result

    # P7 Day 2 — hybrid retrieval (dense + BM25, RRF-fused). Runs with
    # query_embedding=None too: the lexical channel needs no embedding
    # call, so an embed outage now degrades retrieval to BM25-only
    # instead of to NOTHING — the availability upgrade the hybrid day
    # exists for, on top of the exact-token blind-spot fix.
    try:
        similar = rag.hybrid_find_similar_examples(db, narration, query_embedding)
        context = rag.build_context_block(similar)
    except Exception as exc:  # noqa: BLE001 - degrade, don't fail the request
        logger.warning("rag_past_retrieval_failed error=%s", exc)

    policy_chunks_scored: list[tuple[float, object]] = []
    policy_context: str | None = None
    try:
        policy_chunks_scored = rag.hybrid_retrieve_policy_chunks(db, narration, query_embedding)
        policy_context = rag.build_policy_context_block(policy_chunks_scored)
    except Exception as exc:  # noqa: BLE001 - degrade, don't fail the request
        logger.warning("rag_policy_retrieval_failed error=%s", exc)

    # Checked right before the actual generative call, not at the top of
    # the route — RAG's retrieval embedding above doesn't count against
    # this quota, only the structured-extraction call does.
    rate_limiter.acquire()
    result = enrich_narration(narration, context=context, policy_context=policy_context)

    # P2 Day 5 — EARN the citations, don't decorate them. Even if
    # Instructor's function-calling wrote a `policy_citations` list from
    # the model's own output, we overwrite it from the ground-truth
    # retrieval result. The model gets to choose the classification; it
    # does NOT get to choose what to cite. This defeats the "cited a
    # chunk that never landed in the prompt" hallucination class.
    result.policy_citations = [
        Citation(
            doc_id=chunk.doc_id,
            chunk_index=chunk.chunk_index,
            snippet=chunk.content[:280],
            similarity_score=score,
        )
        for score, chunk in policy_chunks_scored
    ]

    # Same reasoning in reverse: the user already has their answer at this
    # point. A failure to embed-for-storage should cost future RAG quality
    # for this one row, not the response that's about to be returned.
    embedding = None
    try:
        embedding = rag.embed_text(raw_client, narration, task_type="RETRIEVAL_DOCUMENT")
    except Exception as exc:  # noqa: BLE001 - degrade, don't fail the request
        logger.warning("rag_embedding_failed error=%s", exc)

    save_enrichment(db, narration, result, embedding=embedding, prompt_version=enrich_prompt_version)

    # Walk 39 — shadow-mode model evaluation. Scheduled POST-response
    # (BackgroundTasks) so the user never waits on the experiment, and
    # only from the single /enrich path (batch passes no task runner —
    # bulk uploads would burn the whole shadow cap on one request). The
    # candidate gets the SAME redacted narration and the SAME retrieval
    # context the primary just answered from: a different prompt would
    # confound the comparison. Cache hits return above this line — a
    # shadow only ever follows a FRESH primary call, whose success is
    # itself the provider-alive check.
    if background_tasks is not None and shadow.should_shadow(db, narration):
        background_tasks.add_task(
            shadow.run_shadow, narration, context, policy_context, result
        )

    return result


@app.post("/enrich", response_model=TransactionEnrichment)
def enrich(
    request: EnrichRequest,
    response: Response,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> TransactionEnrichment:
    # Hardening H3 — the Stripe contract (PROD_HARDENING.md §3). A
    # client that timed out and retried must cost ONE LLM call, not
    # two. Replay happens BEFORE the rate limiter, the breaker, and
    # retrieval — a replay is free by definition. No header = exactly
    # the old behavior.
    request_hash = None
    if idempotency_key:
        request_hash = hashlib.sha256(request.narration.encode("utf-8")).hexdigest()
        stored = get_idempotency_record(db, idempotency_key)
        if stored is not None:
            if stored.request_hash != request_hash:
                # A key names ONE logical operation. Reusing it for
                # different bytes is a client bug that must fail
                # loudly — silently returning the OTHER request's
                # stored answer would be a correctness disaster.
                raise HTTPException(
                    status_code=422,
                    detail="Idempotency-Key was already used with a different request body.",
                )
            response.headers["X-Idempotent-Replay"] = "true"
            return TransactionEnrichment.model_validate_json(stored.response_json)

    # Hardening H4 — the in-flight cap, AFTER the replay fast-path
    # (a replay is free and served even at full capacity) and BEFORE
    # any retrieval/quota/provider work (a shed must cost microseconds).
    try:
        enrich_shed.acquire()
    except LoadShedError as exc:
        logger.warning("enrich_load_shed")
        raise HTTPException(
            status_code=503,
            detail="Server is at capacity (load shed). Please retry shortly.",
            headers={"Retry-After": "1"},
        ) from exc

    try:
        result = _enrich_and_persist(request.narration, db, background_tasks)
        if idempotency_key:
            # Only 200s are stored. Two concurrent retries can both
            # get here; store_idempotency_record resolves the PK race
            # by returning the WINNER's row, and we return THAT —
            # the LLM is nondeterministic, and idempotent must mean
            # one canonical answer, not two equally-valid ones.
            winner = store_idempotency_record(
                db,
                key=idempotency_key,
                request_hash=request_hash,
                response_json=result.model_dump_json(),
            )
            return TransactionEnrichment.model_validate_json(winner.response_json)
        return result

    except RateLimitExceededError as exc:
        logger.warning("enrich_rate_limited scope=%s retry_after=%.1f", exc.scope, exc.retry_after_seconds)
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded ({exc.scope}). Retry after {exc.retry_after_seconds:.0f}s.",
            headers={"Retry-After": str(int(exc.retry_after_seconds) + 1)},
        ) from exc

    except CircuitOpenError as exc:
        # Hardening H2 — the provider is DOWN (breaker open): answer in
        # microseconds instead of holding a thread through a 20s
        # timeout. Distinct detail from the plain provider-503 so an
        # operator reading client logs can tell "we stopped asking"
        # from "we asked and it failed."
        logger.warning("enrich_circuit_open retry_after=%.1f", exc.retry_after_seconds)
        raise HTTPException(
            status_code=503,
            detail="The enrichment provider is unavailable (circuit open). Please retry later.",
            headers={"Retry-After": str(int(exc.retry_after_seconds) + 1)},
        ) from exc

    except InstructorRetryException as exc:
        # Week 3 bug, found via a live eval run: .create() wraps EVERY
        # underlying failure in InstructorRetryException, including a
        # transient provider error that exhausted service.py's own
        # tenacity retry — not just a genuine shape/validation failure.
        # The real APIError (if any) is in exc.__cause__; without this
        # check, an exhausted 503 was silently reported as "your input
        # was unprocessable" (422) instead of "the provider is down" (503).
        cause = exc.__cause__
        if isinstance(cause, APIError) and cause.code in {429, 503, 504}:
            logger.warning("enrich_provider_error code=%s status=%s", cause.code, cause.status)
            raise HTTPException(
                status_code=503,
                detail="The enrichment provider is temporarily unavailable. Please retry.",
            ) from exc

        logger.warning("enrich_validation_failed error=%s", exc)
        raise HTTPException(
            status_code=422,
            detail="Could not extract structured data from this narration.",
        ) from exc

    except httpx.TimeoutException as exc:
        logger.warning("enrich_timeout error=%s", exc)
        raise HTTPException(
            status_code=504,
            detail="The enrichment provider took too long to respond.",
        ) from exc

    except APIError as exc:
        # Defensive only — real usage never reaches here (.create() always
        # wraps this into InstructorRetryException, handled above), but if
        # a future Instructor version ever changes that, this still maps
        # it to the right status instead of a generic 500.
        logger.warning("enrich_provider_error code=%s status=%s", exc.code, exc.status)
        raise HTTPException(
            status_code=503,
            detail="The enrichment provider is temporarily unavailable. Please retry.",
        ) from exc

    except Exception as exc:  # noqa: BLE001 - deliberate catch-all, see below
        # Anything else is unexpected: log it in full server-side, but
        # never leak the raw exception message to the caller. Same
        # principle as GlobalExceptionHandler's Exception.class handler in
        # the Java project.
        logger.error("enrich_unexpected_error", exc_info=exc)
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred.",
        ) from exc

    finally:
        # Every path out of the guarded section — success, 429, 503,
        # 500 — returns the slot. A leaked slot is a silent permanent
        # capacity reduction, the worst kind of shed bug.
        enrich_shed.release()


@app.post("/enrich/batch", response_model=BatchEnrichResponse)
def enrich_batch(request: BatchEnrichRequest, db: Session = Depends(get_db)) -> BatchEnrichResponse:
    # Hardening H4 — a batch holds ONE in-flight slot for its whole
    # run (deliberately coarse: a 50-item batch is one caller, and
    # per-item slots would let one batch monopolize the entire cap).
    try:
        enrich_shed.acquire()
    except LoadShedError as exc:
        logger.warning("enrich_batch_load_shed")
        raise HTTPException(
            status_code=503,
            detail="Server is at capacity (load shed). Please retry shortly.",
            headers={"Retry-After": "1"},
        ) from exc
    try:
        return _enrich_batch_inner(request, db)
    finally:
        enrich_shed.release()


def _enrich_batch_inner(request: BatchEnrichRequest, db: Session) -> BatchEnrichResponse:
    # One bad or slow narration must not fail the other 49 — each item is
    # its own try/except, unlike the single-item route above which is
    # allowed to fail the whole request.
    #
    # §3-12 Walk 1 (Job A): IN-BATCH DEDUP. A real statement upload
    # repeats narrations (the same salary line 12×, the same SIP every
    # month) — before this, 12 identical lines cost 12 LLM calls and 12
    # rate-limiter slots in ONE request: a self-inflicted quota drain.
    # Now each UNIQUE normalized narration is processed once per batch;
    # duplicates replicate its outcome (success AND failure alike — one
    # attempt per unique text per batch; retrying identical bytes in
    # the same request is exactly the double-spend being prevented).
    # One DB row per unique narration too, not one per line.
    results: list[BatchItemResult] = []
    outcomes: dict[str, TransactionEnrichment | Exception] = {}
    deduped = 0
    for index, raw_narration in enumerate(request.narrations):
        narration = normalize_narration(raw_narration)
        if not (MIN_NARRATION_CHARS <= len(narration) <= MAX_NARRATION_CHARS):
            # The per-item cousin of the single route's 422: an empty-after-
            # normalization OR oversized line fails ALONE, the batch
            # continues. The max side matters as much as the min — without
            # it the batch route bypasses the single route's 500-char cap
            # and one oversized item burns an outsized LLM token spend.
            results.append(BatchItemResult(
                index=index, narration=raw_narration,
                success=False, error="InvalidNarration",
            ))
            continue

        if narration in outcomes:
            deduped += 1
            prior = outcomes[narration]
            if isinstance(prior, Exception):
                results.append(BatchItemResult(
                    index=index, narration=raw_narration,
                    success=False, error=type(prior).__name__,
                ))
            else:
                results.append(BatchItemResult(
                    index=index, narration=raw_narration, success=True,
                    merchant=prior.merchant, category=prior.category,
                    transaction_type=prior.transaction_type,
                    confidence=prior.confidence,
                ))
            continue

        try:
            result = _enrich_and_persist(narration, db)
            outcomes[narration] = result
            results.append(BatchItemResult(
                index=index,
                narration=raw_narration,
                success=True,
                merchant=result.merchant,
                category=result.category,
                transaction_type=result.transaction_type,
                confidence=result.confidence,
            ))
        except Exception as exc:  # noqa: BLE001 - per-item isolation, see above
            logger.warning("batch_item_failed index=%d error=%s", index, exc)
            outcomes[narration] = exc
            results.append(BatchItemResult(
                index=index,
                narration=raw_narration,
                success=False,
                error=type(exc).__name__,  # class name only — never the raw message
            ))

    if deduped:
        logger.info("batch_dedup saved_calls=%d unique=%d total=%d",
                    deduped, len(outcomes), len(request.narrations))
    succeeded = sum(1 for r in results if r.success)
    return BatchEnrichResponse(
        total=len(results),
        succeeded=succeeded,
        failed=len(results) - succeeded,
        deduped=deduped,
        results=results,
    )


@app.get("/enrichments", response_model=list[EnrichmentRecordResponse])
def get_enrichments(limit: int = 20, offset: int = 0, db: Session = Depends(get_db)) -> list[EnrichmentRecordResponse]:
    return list_enrichments(db, limit=limit, offset=offset)


@app.get("/stats", response_model=StatsResponse)
def get_stats(db: Session = Depends(get_db)) -> StatsResponse:
    total, average_confidence = get_total_and_average_confidence(db)
    category_breakdown = [
        CategoryCount(category=category, count=count) for category, count in get_category_counts(db)
    ]
    minute_remaining, day_remaining = rate_limiter.remaining()
    return StatsResponse(
        total_enrichments=total,
        average_confidence=average_confidence,
        category_breakdown=category_breakdown,
        rate_limit_remaining_this_minute=minute_remaining,
        rate_limit_remaining_today=day_remaining,
    )


@app.get("/insights/recurring", response_model=RecurringInsightsResponse)
def insights_recurring(
    min_occurrences: int = 3,
    window_days: int | None = None,
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> RecurringInsightsResponse:
    # Business feature (§3-14): the recurring-payee / subscription view.
    # Auth-gated — this is the customer's own transaction history, so it
    # follows P3 invariant #1 (auth-first) like every other data route,
    # unlike the open /stats aggregate which exposes no per-row detail.
    #
    # A pure read path: no LLM call, no rate-limiter slot, no breaker — it
    # reads rows the pipeline already persisted and derives the signal in
    # the DB (GROUP BY + HAVING). Cheap and always-available by
    # construction; the hard part (invalidation, periodicity variance) is
    # named honestly in insights.py, not hidden.
    merchants = [
        RecurringMerchant(**row)
        for row in insights.recurring_merchants(
            db, min_occurrences=min_occurrences, window_days=window_days
        )
    ]
    return RecurringInsightsResponse(
        min_occurrences=max(2, min_occurrences),
        window_days=window_days,
        merchants=merchants,
    )


@app.get("/insights/stopped", response_model=StoppedInsightsResponse)
def insights_stopped(
    min_occurrences: int = 3,
    overdue_factor: float = 2.0,
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> StoppedInsightsResponse:
    # Walk 6 — the proactive sibling of /insights/recurring: recurring payees
    # whose silence exceeds overdue_factor × their OWN cadence. The alert a
    # notification feed would consume ("your Netflix charge stopped"). Same
    # posture as /insights/recurring: pure read, auth-gated, conservative by
    # construction (cadence must be judgeable; one missed cycle never fires).
    merchants = [
        StoppedRecurringMerchant(**row)
        for row in insights.stopped_recurring(
            db, min_occurrences=min_occurrences, overdue_factor=overdue_factor
        )
    ]
    return StoppedInsightsResponse(
        min_occurrences=max(3, min_occurrences),
        overdue_factor=max(1.0, overdue_factor),
        merchants=merchants,
    )


@app.get("/insights/duplicates", response_model=DuplicateChargesResponse)
def insights_duplicates(
    window_hours: float = 48.0,
    min_cadence_days: float = 7.0,
    window_days: int | None = None,
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> DuplicateChargesResponse:
    # Walk 32 — the duplicate-charge signal: a payee whose consecutive charges
    # landed hours apart while its own rhythm is weeks. Same posture as the
    # other /insights routes: pure read, auth-gated, zero LLM spend, and a
    # SIGNAL feed (rhythm-break), never a confirmed-duplicate claim — the
    # honest limits live in insights.duplicate_charges' docstring.
    signals = [
        DuplicateChargeSignal(**row)
        for row in insights.duplicate_charges(
            db,
            window_hours=window_hours,
            min_cadence_days=min_cadence_days,
            window_days=window_days,
        )
    ]
    return DuplicateChargesResponse(
        window_hours=max(0.1, window_hours),
        min_cadence_days=max(1.0, min_cadence_days),
        count=len(signals),
        signals=signals,
    )


@app.get("/insights/digest", response_model=InsightsDigestResponse)
def insights_digest(
    per_section: int = 5,
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> InsightsDigestResponse:
    # Walk 54 — the family capstone: one call for a home-screen digest.
    # Pure composition of the four shipped feeds (zero new signal logic);
    # capped teasers in each section, source ordering preserved, the
    # new-payee day-one guard carried through.
    return InsightsDigestResponse(**insights.digest(db, per_section=per_section))


@app.get("/insights/new", response_model=NewMerchantsResponse)
def insights_new(
    window_days: float = 7.0,
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> NewMerchantsResponse:
    # Walk 44 — the new-payee alert (insights family #4): "money just went to
    # a payee you've NEVER paid before", canonical identity (a new SPELLING of
    # an old payee is not news), newest first. The day-one guard keeps a
    # freshly-seeded account from reading "all your payees are new!" —
    # history_before_window=False means the feed is deliberately empty.
    result = insights.new_merchants(db, window_days=window_days)
    signals = [NewMerchantSignal(**row) for row in result["signals"]]
    return NewMerchantsResponse(
        window_days=max(0.1, window_days),
        history_before_window=result["history_before_window"],
        count=len(signals),
        signals=signals,
    )


@app.get("/metrics")
def metrics_endpoint(key_hash: str = Depends(auth.require_api_key)) -> Response:
    # Walk 47 — Prometheus text exposition over the IN-PROCESS signals
    # (cache counters + kill-switch, circuit state, in-flight vs cap,
    # MCP bucket population). Zero DB, zero network — a scrape can never
    # add load during the incident it observes. DB aggregates stay on
    # /stats and /ops/* (JSON; a SELECT-per-scrape would be self-
    # inflicted load). Auth-gated per the P3 invariant — a Prometheus
    # scrape_config carries the key as a custom header (README recipe).
    from narration_enrichment import metrics as _metrics

    return Response(
        content=_metrics.render(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# Walk 195 — the thin UI (GOAL P-I: "the demo deserves a face"). One static
# file served BY the API itself: zero CORS, zero build step, zero new deps.
# The page is open (it holds no data); every authed panel still presents the
# key per request, and the demo-room rule holds: FREE panels marked FREE,
# the one priced button marked PRICED. Rendering in the page goes through
# textContent only — DB strings are hostile input (walk 149's stored-XSS).
_UI_PATH = Path(__file__).parent / "ui.html"


@app.get("/ui")
def ui_console() -> Response:
    return Response(content=_UI_PATH.read_text(encoding="utf-8"), media_type="text/html")


@app.get("/health/ready")
def health_ready() -> Response:
    # Walk 65 — liveness vs readiness are DIFFERENT questions. /health
    # answers "is the process alive?" (checks NOTHING — restarting won't
    # fix a dead dependency). /health/ready answers "should a load
    # balancer send me traffic?" and checks exactly ONE thing: the DB,
    # with the cheapest possible probe. The LLM provider is DELIBERATELY
    # not checked: it's a priced, external, breaker-guarded dependency —
    # a provider outage makes requests degrade per-request (open circuit
    # -> fast 503s), it does NOT make this instance useless (reads,
    # insights, replay, MCP all still work). Wiring the provider into
    # readiness would turn every provider blip into an orchestrator
    # restart/eviction storm — the health check itself becomes the
    # outage amplifier (HLD H13's rung-1 lesson, inverted).
    from sqlalchemy import text as _sql_text

    from narration_enrichment.db import SessionLocal as _SessionLocal

    try:
        db = _SessionLocal()
        try:
            db.execute(_sql_text("SELECT 1"))
        finally:
            db.close()
    except Exception:
        logger.warning("readiness_check_failed reason=db_unreachable")
        return Response(
            content=json.dumps({"status": "not_ready", "db": "unreachable"}),
            status_code=503,
            media_type="application/json",
        )
    return Response(
        content=json.dumps({"status": "ready", "db": "ok"}),
        media_type="application/json",
    )


# --- MCP arc Day 4: the HTTP transport (streamable-HTTP shape) -----------
#
# POST /mcp is the remote transport over the pure protocol core
# (mcp_server.handle_message). The core is transport-agnostic; this
# route applies HTTP-transport POLICY and nothing else:
#
#   - AUTH: the "work" methods (tools/call, resources/read) require a
#     resolved X-API-Key; discovery (initialize, tools/list,
#     resources/list) is open — capability discovery leaks nothing (the
#     registry names aren't secret, P5 rule). This is the "an untrusted
#     client's work needs an identity" guard, MCP_DESIGN §3.
#   - AUDIT: every work call logs key-prefix + method + tool so an
#     operator can SEE a greedy client per key. Honest observability —
#     an MCP tool call is a cheap DB read, NOT an LlmCall, so it does
#     NOT get a telemetry LlmCall row (faking one would be dishonest).
#   - Notifications (no id → handle_message returns None) → 204.
#
# Deliberately NOT reused here: the LLM rate limiter / load shedder.
# Those guard the EXPENSIVE generative path; an MCP tool call is a
# microsecond SELECT. Reusing them would be cargo-culting a guard on
# the wrong signal (§3-7). The abuse guard this path DOES get is the
# per-key token bucket below (was "flagged, not faked" at D4; shipped
# §3-14 Walk 8): burst-friendly, sustained-rate-bounded, per key.

_MCP_WORK_METHODS = {"tools/call", "resources/read"}


@app.post("/mcp")
def mcp_endpoint(
    request: dict,
    http_request: Request,
    db: Session = Depends(get_db),
):
    method = request.get("method") if isinstance(request, dict) else None

    key_hash: str | None = None
    if method in _MCP_WORK_METHODS:
        raw = http_request.headers.get("X-API-Key")
        if not raw:
            # An MCP work call without an identity. Answer in JSON-RPC so
            # the client's transport layer stays happy, with the auth
            # signal in the error.
            return mcp_server._err(
                request.get("id"), mcp_server.INVALID_REQUEST,
                "authentication required: send X-API-Key for tools/call and resources/read",
            )
        key_hash = auth.verify_and_touch(db, raw)  # raises 401 on a bad key

        # §3-14 Walk 8 — the per-key MCP call budget (was MCP D4's "flagged,
        # not faked" next step, now shipped). Token bucket: generous BURST
        # (a real agent fires several calls per reasoning step), bounded
        # SUSTAINED rate (nothing legitimate loops a tool 10k/min). One
        # greedy client starves only ITSELF — per-key isolation. Refusal is
        # JSON-RPC (not HTTP 429) so the client's wire layer stays coherent,
        # with the exact retry-after in the message.
        allowed, retry_after = token_bucket.mcp_budget.try_acquire(key_hash)
        if not allowed:
            logger.warning("mcp_rate_limited key=%s retry_after=%.1f", key_hash[:8], retry_after)
            return mcp_server._err(
                request.get("id"), mcp_server.RATE_LIMITED,
                f"per-key MCP call budget exhausted; retry after {retry_after:.1f}s",
            )

        tool = (request.get("params") or {}).get("name") if isinstance(request.get("params"), dict) else None
        logger.info("mcp_work_call key=%s method=%s tool=%s", key_hash[:8], method, tool)

    response = mcp_server.handle_message(db, request, api_key_hash=key_hash)
    if response is None:
        # A notification — nothing to return on the wire.
        return Response(status_code=204)
    return response


# --- P3 Day 5: eval-as-a-system ------------------------------------------
#
# Read-only observability layer for the eval pipeline. No LLM code
# changes here; run_eval.py writes into eval_runs + eval_results
# alongside the existing JSON report, and this endpoint surfaces
# the persisted history for trend analysis. Not auth-gated in P3
# (dev-only visibility); a real deployment would put an admin gate
# on it.


@app.get("/eval/history", response_model=EvalHistoryResponse)
def eval_history(
    case_id: str | None = None,
    limit: int = 20,
    db: Session = Depends(get_db),
) -> EvalHistoryResponse:
    if case_id:
        results = get_eval_history_for_case(db, case_id=case_id, limit=limit)
        details = [
            EvalResultDetail(
                case_id=r.case_id,
                passed=bool(r.passed),
                expected=r.expected,
                actual=r.actual,
                latency_ms=r.latency_ms,
                error=r.error,
                run_started_at=r.run.started_at,
            )
            for r in results
        ]
        return EvalHistoryResponse(details=details, per_case_rollup=[])

    rollup = [
        EvalCasePassRate(case_id=cid, passed=int(p or 0), total=int(t or 0))
        for cid, p, t in get_eval_pass_rate_by_case(db, limit_per_case=limit)
    ]
    return EvalHistoryResponse(per_case_rollup=rollup, details=[])


# --- P2: policy corpus management ---------------------------------------
#
# Design note: /policies/ingest is a control-plane operation, distinct
# from the /enrich data-plane path. It has its own error mapping:
# failure to embed => 502 (the provider let us down), unchanged =>
# 200 with a truthful `unchanged=true` flag, valid empty content =>
# 400 (caller bug). No rate limiter on this path — the daily-cap
# quota exists to protect /enrich from being starved by a runaway
# batch ingest, and if it applied here too a big fresh corpus ingest
# would eat every enrichment slot for the day. Ingest is a rare,
# planned op; keeping it off the shared quota is deliberate.


@app.post("/policies/ingest", response_model=PolicyIngestResponse)
def policies_ingest(
    request: PolicyIngestRequest, db: Session = Depends(get_db)
) -> PolicyIngestResponse:
    raw_client = get_raw_client()

    def _embed(text: str) -> list[float]:
        return rag.embed_text(raw_client, text, task_type="RETRIEVAL_DOCUMENT")

    # P2 Day 4: upload the raw doc to S3 first, then run the ingest
    # with the resulting URI recorded on the PolicyDoc row. Order
    # matters:
    #   S3 first  → if S3 is down, we bail early with 503, no wasted
    #               embedding budget spent on a doc that would have
    #               ended up sourceless.
    #   Embed after → if embed fails after a successful upload, we
    #               leave at most one orphan S3 object (sweepable
    #               later); no half-embedded chunks in SQLite.
    # If S3 isn't configured (POLICY_S3_BUCKET empty), skip the
    # upload cleanly and record source_uri=None — that's the dev
    # path, exercised by every test in test_policy_api.py.
    source_uri: str | None = None
    if s3_store.is_configured():
        try:
            source_uri = s3_store.put_raw_doc(request.doc_id, request.content)
        except Exception as exc:  # noqa: BLE001
            # boto3 raises many concrete client-error types (BotoCoreError,
            # ClientError, EndpointConnectionError, ...). Catch broadly here
            # and let the S3-specific detail live in the log line; the
            # client just needs to know "storage layer is down, retry."
            logger.warning("policy_doc_s3_upload_failed doc_id=%s error=%s", request.doc_id, exc)
            raise HTTPException(
                status_code=503,
                detail="Policy-doc durable storage is temporarily unavailable. Please retry.",
            ) from exc

    try:
        result = ingest_policy_doc(
            db,
            doc_id=request.doc_id,
            title=request.title,
            content=request.content,
            embed_fn=_embed,
            source_uri=source_uri,
        )
    except ValueError as exc:
        # Empty content or a chunker→0 divergence — 400, caller bug.
        logger.warning("policy_ingest_invalid doc_id=%s error=%s", request.doc_id, exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except APIError as exc:
        # Embedding provider failure — abort the ingest (no
        # partial-embed state), tell the caller to retry. Same 503
        # shape as /enrich's provider-error path so the client
        # doesn't need to learn a new error language for this route.
        logger.warning("policy_ingest_provider_error doc_id=%s code=%s", request.doc_id, exc.code)
        raise HTTPException(
            status_code=503,
            detail="The embedding provider is temporarily unavailable. Please retry.",
        ) from exc
    except Exception as exc:  # noqa: BLE001
        logger.error("policy_ingest_unexpected_error doc_id=%s", request.doc_id, exc_info=exc)
        raise HTTPException(status_code=500, detail="An unexpected error occurred.") from exc

    return PolicyIngestResponse(
        doc_id=result.doc_id,
        chunks_ingested=result.chunks_ingested,
        unchanged=result.unchanged,
        checksum=result.checksum,
    )


@app.get("/policies", response_model=list[PolicyDocSummary])
def policies_list(db: Session = Depends(get_db)) -> list[PolicyDocSummary]:
    return [
        PolicyDocSummary(
            doc_id=doc.doc_id,
            title=doc.title,
            source_uri=doc.source_uri,
            chunk_count=count,
            ingested_at=doc.ingested_at,
        )
        for doc, count in list_policy_docs(db)
    ]


# --- P4 Day 2: async ingestion (API side) --------------------------------
#
# The fast half of the API+Worker split (P4_DESIGN.md §2): validate,
# dedup, record a job row, COMMIT, then best-effort enqueue — the 202
# comes back in milliseconds regardless of how slow embedding is or
# whether the queue is even reachable. The worker (Day 3) does the
# heavy half. Auth-gated from the first commit per P3's invariant #1
# ("auth-first is the default posture") — unlike the sync ingest,
# which predates the auth layer and stays open for P1/P2 compat.


@app.post("/policies/ingest-async", response_model=IngestAsyncResponse, status_code=202)
def policies_ingest_async(
    request: PolicyIngestRequest,
    response: Response,
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> IngestAsyncResponse:
    # Same service-level guard as the sync path: a whitespace-only body
    # passes Pydantic's min_length=1 but is a caller bug. Reject at
    # intake — never park a job the worker is guaranteed to DEAD-letter.
    if not request.content.strip():
        raise HTTPException(status_code=400, detail="policy doc content is empty")

    checksum = compute_checksum(request.content)

    # Idempotency fast-path 1 (P4_DESIGN.md §6): these exact bytes were
    # already ingested to completion — the honest answer is "done,
    # unchanged", costing zero queue slots and zero embedding budget.
    done = find_ingest_job_by_checksum(
        db, doc_id=request.doc_id, checksum=checksum, statuses=(JOB_DONE,)
    )
    if done is not None:
        response.status_code = 200
        return IngestAsyncResponse(
            job_id=done.id, doc_id=done.doc_id, status=JOB_DONE, unchanged=True
        )

    # Idempotency fast-path 2: identical work is already queued or in
    # flight — hand back THAT job_id instead of double-queueing it.
    active = find_ingest_job_by_checksum(
        db, doc_id=request.doc_id, checksum=checksum, statuses=(JOB_QUEUED, JOB_PROCESSING)
    )
    if active is not None:
        return IngestAsyncResponse(
            job_id=active.id, doc_id=active.doc_id, status=active.status
        )

    # Intake valve (P4_DESIGN.md §8): an unbounded queue in front of a
    # 5/min worker is a promise the system can't keep. Refuse honestly,
    # with the same 429 + Retry-After contract the rate limiter set.
    settings = get_settings()
    if count_ingest_backlog(db) >= settings.ingest_max_backlog:
        raise HTTPException(
            status_code=429,
            detail="Ingest backlog is full. Retry later.",
            headers={"Retry-After": "60"},
        )

    job = create_ingest_job(
        db,
        job_id=str(_uuid.uuid4()),
        doc_id=request.doc_id,
        title=request.title,
        content=request.content,
        checksum=checksum,
    )

    # Best-effort, strictly AFTER the commit above (P4_DESIGN.md §5):
    # the job row is the truth, this send is the hint. If it fails, the
    # job sits QUEUED and the recovery sweep (Day 5) re-sends it — the
    # caller still gets its 202 because the work IS durably accepted.
    try:
        job_queue.get_queue().send(job.id)
    except Exception as exc:  # noqa: BLE001 - degrade, don't fail the intake
        logger.warning("ingest_enqueue_failed job_id=%s error=%s", job.id, exc)

    return IngestAsyncResponse(job_id=job.id, doc_id=job.doc_id, status=JOB_QUEUED)


@app.get("/jobs/{job_id}", response_model=IngestJobStatusResponse)
def get_job_status(
    job_id: str,
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> IngestJobStatusResponse:
    job = get_ingest_job(db, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    return IngestJobStatusResponse(
        job_id=job.id,
        doc_id=job.doc_id,
        status=job.status,
        attempts=job.attempts,
        error=job.error,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
    )


@app.post("/jobs/{job_id}/retry", response_model=IngestJobStatusResponse)
def retry_job(
    job_id: str,
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> IngestJobStatusResponse:
    # §3-14 walk 35 — the "no row is ever lost" story gets its second
    # half. DEAD is a PARKED state, not a dropped one (P4_DESIGN.md §7)
    # — but until now un-parking it meant hand-editing the DB. This is
    # the operator lever: FAILED|DEAD → QUEUED via one CAS (racing the
    # sweep/worker safely), fresh attempts budget, then the same
    # best-effort post-commit hint as intake. Deliberately BYPASSES the
    # 429 intake valve: the row already exists (no new work accepted),
    # and the requeue population is bounded by the DEAD count itself.
    if not requeue_ingest_job(db, job_id):
        job = get_ingest_job(db, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        raise HTTPException(
            status_code=409,
            detail=f"Job is {job.status}; only FAILED or DEAD jobs can be retried.",
        )

    try:
        job_queue.get_queue().send(job_id)
    except Exception as exc:  # noqa: BLE001 - row is truth; sweep re-sends the hint
        logger.warning("retry_enqueue_failed job_id=%s error=%s", job_id, exc)

    job = get_ingest_job(db, job_id)
    assert job is not None  # the CAS just matched this id
    return IngestJobStatusResponse(
        job_id=job.id,
        doc_id=job.doc_id,
        status=job.status,
        attempts=job.attempts,
        error=job.error,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
    )


@app.get("/ops/ingest", response_model=OpsIngestResponse)
def ops_ingest(
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> OpsIngestResponse:
    # P4 Day 5 — the backpressure dashboard (P4_DESIGN.md §8). All
    # reads: the jobs table already IS the persisted observability
    # (P3 invariant #4 — the data exists because the pipeline wrote
    # it, not because a metrics side-channel copied it), so this
    # route is aggregation + two queue-attribute peeks, nothing more.
    from datetime import datetime, timezone

    queued = list_ingest_jobs_by_status(db, JOB_QUEUED)
    oldest_age: float | None = None
    if queued:
        oldest = queued[0].created_at
        if oldest.tzinfo is None:
            oldest = oldest.replace(tzinfo=timezone.utc)
        oldest_age = max(0.0, (datetime.now(timezone.utc) - oldest).total_seconds())

    return OpsIngestResponse(
        queue_depth=job_queue.get_queue().depth(),
        dlq_depth=job_queue.dlq_depth(),
        jobs=count_ingest_jobs_by_status(db),
        oldest_queued_age_seconds=oldest_age,
    )


@app.get("/ops/llm", response_model=OpsLlmResponse)
def ops_llm(
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> OpsLlmResponse:
    # P7 Day 3 — the cost/latency dashboard the router stands on.
    # Aggregation in Python over TODAY's rows: honest at this volume
    # (P7_DESIGN names the at-scale replacements). Token sums are None
    # when no call carried usage — None is "unknown", never fake 0.
    rows = list_llm_calls_today(db)
    surfaces: dict[str, OpsLlmSurfaceStats] = {}
    for surface in sorted({r.surface for r in rows}):
        mine = [r for r in rows if r.surface == surface]
        latencies = sorted(r.latency_ms for r in mine)

        def _pct(p: float) -> float:
            idx = min(len(latencies) - 1, max(0, round(p * (len(latencies) - 1))))
            return float(latencies[idx])

        prompt_total = [r.prompt_tokens for r in mine if r.prompt_tokens is not None]
        completion_total = [r.completion_tokens for r in mine if r.completion_tokens is not None]
        cached_total = [r.cached_tokens for r in mine if r.cached_tokens is not None]
        versions = sorted({r.prompt_version for r in mine if r.prompt_version is not None})
        surfaces[surface] = OpsLlmSurfaceStats(
            calls=len(mine),
            ok=sum(1 for r in mine if r.outcome == "ok"),
            provider_down=sum(1 for r in mine if r.outcome == "provider_down"),
            error=sum(1 for r in mine if r.outcome == "error"),
            p50_latency_ms=_pct(0.50) if latencies else None,
            p95_latency_ms=_pct(0.95) if latencies else None,
            prompt_tokens=sum(prompt_total) if prompt_total else None,
            completion_tokens=sum(completion_total) if completion_total else None,
            cached_tokens=sum(cached_total) if cached_total else None,
            prompt_versions=versions or None,
        )

    spent = sum_llm_cost_today(db)
    settings = get_settings()
    from narration_enrichment import prompt_registry

    return OpsLlmResponse(
        surfaces=surfaces,
        budget=OpsLlmBudget(
            daily_limit_usd=settings.llm_daily_budget_usd,
            spent_est_usd=round(spent, 6),
            exceeded=spent > settings.llm_daily_budget_usd,
        ),
        active_prompts=prompt_registry.active_versions(),
    )


@app.post("/ops/backfill-embeddings", response_model=OpsBackfillResponse)
def ops_backfill_embeddings(
    limit: int = 10,
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> OpsBackfillResponse:
    """Walk 128 — repair the embed-outage scar. Rows saved while the embedding
    endpoint was down carry embedding=None FOREVER: BM25 resurrects them in
    retrieval (the P7 design), but the dense channel and the semantic cache
    never see them again. This lever re-embeds them in small, operator-sized
    bites.

    Design rules:
    - EXPLICIT lever, never a background job: each fill is a real quota'd
      embedding call, so the operator decides when and how much (Card 8 —
      a lever's spend must be a decision, and its state observable: the
      counts in the response ARE the state).
    - `limit` clamped 1..50 (caps are API, Card 13) — a hostile/fat-fingered
      ?limit=100000 becomes a bounded bite, not a quota massacre.
    - STOP on the first embed failure: one failure means the provider is
      (still) sick — burning the rest of the bite buys nothing. The class
      name is reported, never the message.
    - PII-safe by construction: the stored narration was redacted at the
      door (walk 4), so re-embedding it sends nothing the original didn't.
    """
    limit = max(1, min(limit, 50))
    missing_before = count_records_missing_embedding(db)
    raw_client = get_raw_client()
    attempted = 0
    filled = 0
    stopped_on_error: str | None = None
    for record in list_records_missing_embedding(db, limit):
        attempted += 1
        try:
            emb = rag.embed_text(raw_client, record.narration, task_type="RETRIEVAL_DOCUMENT")
        except Exception as exc:  # noqa: BLE001 - classify-and-stop, never 500
            stopped_on_error = type(exc).__name__
            logger.warning("backfill_embed_failed error=%s", exc)
            break
        if emb is None:
            stopped_on_error = "EmbedReturnedNone"
            break
        record.embedding = json.dumps(emb)
        db.commit()
        filled += 1
    return OpsBackfillResponse(
        missing_before=missing_before,
        attempted=attempted,
        filled=filled,
        remaining=count_records_missing_embedding(db),
        stopped_on_error=stopped_on_error,
    )


@app.get("/ops/gaps", response_model=OpsGapsResponse)
def ops_gaps(
    limit: int = 20,
    key_hash: str = Depends(auth.require_api_key),
    db: Session = Depends(get_db),
) -> OpsGapsResponse:
    """Walk 138 — the knowledge-gap feed. Questions the corpus could not
    ground (walk-134 verdicts weak/empty, persisted on the assistant
    turn) ARE the corpus backlog: each row is a candidate policy doc /
    data fix, and `verdict_counts` gives the denominator that turns the
    list into a RATE worth alerting on. 'unknown' rows are deliberately
    not gaps — embed outages are operational noise, not coverage holes.
    Zero LLM spend; limit clamped (caps are API, Card 13)."""
    limit = max(1, min(limit, 50))
    gaps = [
        KnowledgeGap(
            question=question,
            answer=turn.content,
            verdict=turn.retrieval_confidence,
            session_id=turn.session_id,
            created_at=turn.created_at,
        )
        for turn, question in list_knowledge_gaps(db, limit)
    ]
    return OpsGapsResponse(
        verdict_counts=count_retrieval_verdicts(db), gaps=gaps
    )


@app.get("/ops/cache", response_model=OpsCacheResponse)
def ops_cache(
    key_hash: str = Depends(auth.require_api_key),
) -> OpsCacheResponse:
    # The semantic-cache dashboard. hit_rate is the money metric: every hit is
    # an LLM call + its latency NOT spent. In-process counters, like the limiter.
    return OpsCacheResponse(**semantic_cache.get_stats())


# Walk 79 — captured once at import = process start. Deliberately NOT a
# function call per request: "when did THIS process come up" is the fact
# an on-call needs to distinguish a fresh deploy from a never-restarted
# old process (the classic failed-rollout: pipeline green, pod old).
_PROCESS_STARTED_AT = _dt.now(_tz.utc)


@app.get("/ops/version", response_model=OpsVersionResponse)
def ops_version(
    key_hash: str = Depends(auth.require_api_key),
) -> OpsVersionResponse:
    now = _dt.now(_tz.utc)
    return OpsVersionResponse(
        app="narration-enrichment",
        git_sha=get_settings().git_sha,
        started_at=_PROCESS_STARTED_AT.isoformat(),
        uptime_seconds=round((now - _PROCESS_STARTED_AT).total_seconds(), 3),
    )


# --- P3 chat routes ------------------------------------------------------
#
# All four routes below require X-API-Key (Depends(require_api_key))
# and resolve to a key_hash the route uses for ownership attribution.
# Missing or wrong keys are rejected identically per auth.py's
# existence-hiding rule.
#
# Day 3 ships the plumbing with a DETERMINISTIC ECHO answer as the
# stub for POST /chat/{id}/message -- proves the memory-write path,
# the ownership check, and the response schema before Day 4 swaps
# in the real LLM call and its cost / flakiness. If a bug shows up
# after Day 4, we know from this day's tests that it's an LLM-side
# problem, not a plumbing bug.


@app.get("/ops/drift/input", response_model=OpsInputDriftResponse)
def ops_drift_input(
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> OpsInputDriftResponse:
    # Walk 133 — the INPUT half of layer 3: are the NARRATIONS themselves
    # moving (new upstream format, new customer segment), measured on the
    # embeddings we already store? Zero quota. The threshold is a z-score
    # against the baseline's own day-to-day wobble — self-calibrated, not
    # a magic distance constant.
    report = drift.build_input_report(db)
    return OpsInputDriftResponse(
        current_rows=report.current_rows,
        baseline_days_used=report.baseline_days_used,
        min_rows=report.min_rows,
        centroid_distance=report.centroid_distance,
        baseline_mean_distance=report.baseline_mean_distance,
        baseline_std_distance=report.baseline_std_distance,
        z_score=report.z_score,
        verdict=report.verdict,
        thresholds={"z_moderate": drift.INPUT_Z_MODERATE, "z_major": drift.INPUT_Z_MAJOR},
    )


@app.get("/ops/drift", response_model=OpsDriftResponse)
def ops_drift(
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> OpsDriftResponse:
    # Walk 41 — prediction drift: PSI of the last-24h category mix vs
    # the preceding baseline window. The alert line an operator reads
    # BEFORE customers notice classification quality moved.
    settings = get_settings()
    report = drift.build_report(db)
    return OpsDriftResponse(
        baseline_rows=report.baseline_rows,
        current_rows=report.current_rows,
        min_rows=report.min_rows,
        baseline_days=settings.drift_baseline_days,
        psi=report.psi,
        verdict=report.verdict,
        thresholds={"moderate": drift.PSI_MODERATE, "major": drift.PSI_MAJOR},
        categories=[
            DriftCategoryShare(
                category=s.category,
                baseline_share=s.baseline_share,
                current_share=s.current_share,
                psi_contribution=s.psi_contribution,
            )
            for s in report.categories
        ],
    )


@app.get("/ops/shadow", response_model=OpsShadowResponse)
def ops_shadow(
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> OpsShadowResponse:
    # Walk 39 — the shadow experiment's rollup: the number a model-
    # rollout decision reads. Same honesty rules as /ops/llm: rates are
    # None (no evidence), never fake 0.0, until something compared.
    settings = get_settings()
    rows = list_shadow_runs_today(db)
    compared = [r for r in rows if r.outcome == "ok"]
    errors = sum(1 for r in rows if r.outcome == "error")

    agreement_rate = None
    category_rate = None
    confidence_delta = None
    if compared:
        agreement_rate = sum(1 for r in compared if r.agreed) / len(compared)
        category_rate = (
            sum(1 for r in compared if r.shadow_category == r.primary_category)
            / len(compared)
        )
        confidence_delta = sum(
            r.shadow_confidence - r.primary_confidence for r in compared
        ) / len(compared)

    disagreements = [
        ShadowDisagreement(
            narration=r.narration,
            primary_category=r.primary_category,
            primary_transaction_type=r.primary_transaction_type,
            shadow_category=r.shadow_category,
            shadow_transaction_type=r.shadow_transaction_type,
        )
        for r in compared
        if not r.agreed
    ][-5:]  # the freshest handful — enough to eyeball, not a dump

    return OpsShadowResponse(
        enabled=bool(settings.shadow_model),
        shadow_model=settings.shadow_model or None,
        runs_today=len(rows),
        compared=len(compared),
        errors=errors,
        agreement_rate=agreement_rate,
        category_agreement_rate=category_rate,
        avg_confidence_delta=confidence_delta,
        daily_cap=settings.shadow_daily_cap,
        cap_remaining=max(0, settings.shadow_daily_cap - count_shadow_runs_today(db)),
        disagreements=disagreements,
    )


@app.post("/chat/session", response_model=ChatSessionResponse, status_code=201)
def chat_create_session(
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> ChatSessionResponse:
    session_id = str(_uuid.uuid4())
    session = create_chat_session(db, session_id=session_id, api_key_hash=key_hash)
    return ChatSessionResponse(session_id=session.id, created_at=session.created_at)


@app.post("/chat/{session_id}/message", response_model=ChatReply)
def chat_send_message(
    session_id: str,
    request: ChatMessageRequest,
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> ChatReply:
    # Existence-hiding: 'no such session' and 'session belongs to a
    # different key' both return 404 with the same body. An attacker
    # who could distinguish them would enumerate valid session ids
    # by watching status codes.
    session = get_chat_session_owned_by(db, session_id=session_id, api_key_hash=key_hash)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")

    # Persist the user turn first — the response is derived FROM the
    # session state (post user turn), so the user turn has to land
    # in the DB before the assistant turn is generated.
    append_chat_turn(db, session_id=session_id, role="user", content=request.message.strip())

    # P3 Day 4: real LLM call via chat_service. Failure semantics
    # mirror /enrich exactly -- InstructorRetryException wraps
    # transient provider errors in __cause__, so map those to 503.
    # Non-transient failures map to 503 too here (unlike /enrich's
    # 422 for validation failures) because the chat surface has no
    # meaningful "your input was unprocessable" case -- the user's
    # message already passed Pydantic min_length. Anything the LLM
    # can't process is a provider-side thing.
    try:
        return chat_service.answer_message(
            db, session_id=session_id, user_message=request.message.strip()
        )
    except CircuitOpenError as exc:
        logger.warning("chat_circuit_open retry_after=%.1f", exc.retry_after_seconds)
        raise HTTPException(
            status_code=503,
            detail="The chat provider is unavailable (circuit open). Please retry later.",
            headers={"Retry-After": str(int(exc.retry_after_seconds) + 1)},
        ) from exc
    except InstructorRetryException as exc:
        cause = exc.__cause__
        if isinstance(cause, APIError) and cause.code in {429, 503, 504}:
            logger.warning("chat_provider_error code=%s status=%s", cause.code, cause.status)
            raise HTTPException(
                status_code=503,
                detail="The chat provider is temporarily unavailable. Please retry.",
            ) from exc
        # Any other InstructorRetryException on chat is still
        # "provider layer couldn't produce a valid reply" -- kick
        # it back as a 503 rather than trying to distinguish
        # validation vs transient at the chat surface.
        logger.warning("chat_llm_reply_invalid error=%s", exc)
        raise HTTPException(
            status_code=503,
            detail="The chat provider is temporarily unavailable. Please retry.",
        ) from exc
    except httpx.TimeoutException as exc:
        logger.warning("chat_timeout error=%s", exc)
        raise HTTPException(
            status_code=504,
            detail="The chat provider took too long to respond.",
        ) from exc
    except APIError as exc:
        logger.warning("chat_provider_error code=%s status=%s", exc.code, exc.status)
        raise HTTPException(
            status_code=503,
            detail="The chat provider is temporarily unavailable. Please retry.",
        ) from exc
    except Exception as exc:  # noqa: BLE001
        logger.error("chat_unexpected_error", exc_info=exc)
        raise HTTPException(status_code=500, detail="An unexpected error occurred.") from exc


@app.post("/chat/{session_id}/stream")
def chat_stream_message(
    session_id: str,
    request: ChatMessageRequest,
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> StreamingResponse:
    # §3-14 walk 42 — SSE progress streaming for /chat.
    #
    # DELIBERATELY progress-events, NOT token streaming (§3-7): the
    # final answer here is ONE Instructor-validated structured object
    # whose citations/tool-trail are overwritten from ground truth
    # AFTER generation — token-streaming it would ship unvalidated,
    # un-earned text and then contradict it. The honest latency win on
    # an agentic surface is showing the WORK (retrieval done, thinking,
    # tool ran) while the ~seconds-long loop runs; the final event is
    # the exact same ChatReply JSON POST /message returns.
    #
    # The SSE trap this route designs around: the status code is sent
    # with the FIRST byte, so everything refusable must be refused
    # BEFORE streaming starts (401 via the dependency, 404 below) —
    # after that, failures become an `error` EVENT on a 200 stream,
    # never a status code. Clients must treat `error` as terminal.
    session = get_chat_session_owned_by(db, session_id=session_id, api_key_hash=key_hash)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")

    message = request.message.strip()
    append_chat_turn(db, session_id=session_id, role="user", content=message)

    events: queue.Queue = queue.Queue()

    def _work() -> None:
        # One request = one worker thread = the ONLY toucher of `db`
        # after the user-turn insert above (SQLite connect_args allow
        # the handoff; access is sequential, never concurrent).
        try:
            reply = chat_service.answer_message(
                db,
                session_id=session_id,
                user_message=message,
                on_event=lambda kind, data: events.put((kind, data)),
            )
            events.put(("final", reply.model_dump()))
        except CircuitOpenError as exc:
            events.put((
                "error",
                {
                    "detail": "The chat provider is unavailable (circuit open). Please retry later.",
                    "retry_after_seconds": int(exc.retry_after_seconds) + 1,
                },
            ))
        except Exception as exc:  # noqa: BLE001 - same bucket the sync route maps to 503
            logger.warning("chat_stream_failed session_id=%s error=%s", session_id, exc)
            events.put((
                "error",
                {"detail": "The chat provider is temporarily unavailable. Please retry."},
            ))
        finally:
            events.put(None)  # stream-close sentinel, ALWAYS sent

    def _gen():
        # The worker starts when the response is first consumed, not
        # at route return — no work happens for a client that never
        # reads its stream.
        threading.Thread(target=_work, daemon=True).start()
        while True:
            item = events.get()
            if item is None:
                break
            kind, data = item
            yield f"event: {kind}\ndata: {json.dumps(data)}\n\n"

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={
            # Both headers exist for proxies: an intermediary that
            # buffers or caches an event stream silently turns it back
            # into a (slower) non-streaming response.
            "Cache-Control": "no-store",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/chat/{session_id}", response_model=ChatSessionHistory)
def chat_get_history(
    session_id: str,
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> ChatSessionHistory:
    session = get_chat_session_owned_by(db, session_id=session_id, api_key_hash=key_hash)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    turns = list_chat_turns(db, session_id=session_id)
    return ChatSessionHistory(
        session_id=session.id,
        created_at=session.created_at,
        last_active_at=session.last_active_at,
        turns=[ChatTurnResponse.model_validate(t) for t in turns],
    )


@app.delete("/chat/{session_id}", status_code=204)
def chat_delete_session(
    session_id: str,
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> None:
    # Idempotent: 204 whether the session existed under this key or
    # not. Same "don't leak existence" rule -- distinguishing 'not
    # found' from 'not yours' would enumerate valid session ids.
    delete_chat_session(db, session_id=session_id, api_key_hash=key_hash)


# --- P6 disputes (Day 2: CRUD only — the agent loop lands Day 3, the
#     human gate Day 4) ----------------------------------------------------
#
# All routes auth-gated from the moment they exist (P3 invariant #1).
# "No such dispute" and "someone else's dispute" both 404 with the same
# body (invariant #2 — existence hiding).


@app.post("/disputes", response_model=DisputeResponse, status_code=201)
def disputes_create(
    request: DisputeCreateRequest,
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> DisputeResponse:
    dispute = create_dispute(
        db,
        dispute_id=str(_uuid.uuid4()),
        api_key_hash=key_hash,
        enrichment_id=request.enrichment_id,
        claim_text=request.claim_text.strip(),
    )
    return _dispute_response(dispute)


@app.get("/disputes", response_model=list[DisputeResponse])
def disputes_list(
    limit: int = 20,
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> list[DisputeResponse]:
    return [
        _dispute_response(d)
        for d in list_disputes_for_key(db, api_key_hash=key_hash, limit=limit)
    ]


@app.get("/disputes/{dispute_id}", response_model=DisputeDetail)
def disputes_get(
    dispute_id: str,
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> DisputeDetail:
    dispute = get_dispute_owned_by(db, dispute_id=dispute_id, api_key_hash=key_hash)
    if dispute is None:
        raise HTTPException(status_code=404, detail="Dispute not found.")
    steps = list_agent_steps(db, dispute_id=dispute_id)
    base = _dispute_response(dispute)
    return DisputeDetail(
        **base.model_dump(),
        steps=[AgentStepResponse.model_validate(s) for s in steps],
    )


@app.post("/disputes/{dispute_id}/run", response_model=DisputeResponse)
def disputes_run(
    dispute_id: str,
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> DisputeResponse:
    """P6 Day 3 — drive the agent loop to PROPOSED/ESCALATED.

    Idempotent-ish: an already-PROPOSED dispute returns as-is (no LLM
    spent); a terminal dispute is 409. LLM failures leave the dispute
    at its last checkpoint — a retry resumes from there (the loop's
    whole design). Error ladder mirrors /chat: everything
    provider-shaped is a 503/504, never a leaked exception message.
    """
    dispute = get_dispute_owned_by(db, dispute_id=dispute_id, api_key_hash=key_hash)
    if dispute is None:
        raise HTTPException(status_code=404, detail="Dispute not found.")

    try:
        result = dispute_agent.run_dispute_agent(db, dispute_id=dispute_id)
        return _dispute_response(result)
    except ValueError as exc:
        # Terminal dispute — the state machine refused. 409, state shown.
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except InstructorRetryException as exc:
        cause = exc.__cause__
        code = 503
        detail = "The agent's LLM provider is temporarily unavailable. The dispute is resumable — retry."
        if not (isinstance(cause, APIError) and cause.code in {429, 503, 504}):
            logger.warning("dispute_agent_reply_invalid dispute=%s error=%s", dispute_id, exc)
        else:
            logger.warning("dispute_agent_provider_error dispute=%s code=%s", dispute_id, cause.code)
        raise HTTPException(status_code=code, detail=detail) from exc
    except httpx.TimeoutException as exc:
        logger.warning("dispute_agent_timeout dispute=%s", dispute_id)
        raise HTTPException(
            status_code=504,
            detail="The agent's LLM provider took too long. The dispute is resumable — retry.",
        ) from exc
    except APIError as exc:
        logger.warning("dispute_agent_provider_error dispute=%s code=%s", dispute_id, exc.code)
        raise HTTPException(
            status_code=503,
            detail="The agent's LLM provider is temporarily unavailable. The dispute is resumable — retry.",
        ) from exc
    except Exception as exc:  # noqa: BLE001
        logger.error("dispute_agent_unexpected dispute=%s", dispute_id, exc_info=exc)
        raise HTTPException(status_code=500, detail="An unexpected error occurred.") from exc


# --- P6 Day 4: the human gate ---------------------------------------------
#
# These two routes are the ONLY paths across PROPOSED → terminal.
# They are not registry tools, so the agent loop cannot reach them by
# construction (P6_DESIGN §6) — the gate is structural, same philosophy
# as earned citations: enforced in code, not requested in prompt.


@app.post("/disputes/{dispute_id}/approve", response_model=DisputeResponse)
def disputes_approve(
    dispute_id: str,
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> DisputeResponse:
    dispute = get_dispute_owned_by(db, dispute_id=dispute_id, api_key_hash=key_hash)
    if dispute is None:
        raise HTTPException(status_code=404, detail="Dispute not found.")
    try:
        dispute.mark_approved()
    except ValueError as exc:
        # Not PROPOSED — nothing to approve (or already resolved). The
        # state machine's message names the actual state; no probing
        # value in hiding it from the resource's own owner.
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    db.commit()
    logger.info("dispute_approved dispute=%s", dispute_id)
    return _dispute_response(dispute)


@app.post("/disputes/{dispute_id}/reject", response_model=DisputeResponse)
def disputes_reject(
    dispute_id: str,
    request: DisputeRejectRequest,
    db: Session = Depends(get_db),
    key_hash: str = Depends(auth.require_api_key),
) -> DisputeResponse:
    dispute = get_dispute_owned_by(db, dispute_id=dispute_id, api_key_hash=key_hash)
    if dispute is None:
        raise HTTPException(status_code=404, detail="Dispute not found.")
    try:
        dispute.mark_rejected(reason=request.reason.strip())
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    db.commit()
    logger.info("dispute_rejected dispute=%s", dispute_id)
    return _dispute_response(dispute)


def _dispute_response(d) -> DisputeResponse:
    return DisputeResponse(
        dispute_id=d.id,
        status=d.status,
        dispute_class=d.dispute_class,
        claim_text=d.claim_text,
        enrichment_id=d.enrichment_id,
        escalation_reason=d.escalation_reason,
        rejection_reason=d.rejection_reason,
        proposal_json=d.proposal_json,
        llm_calls_used=d.llm_calls_used,
        created_at=d.created_at,
        resolved_at=d.resolved_at,
    )


@app.delete("/policies/{doc_id}", status_code=204)
def policies_delete(doc_id: str, db: Session = Depends(get_db)) -> None:
    # Idempotent by design — DELETE on a missing doc_id returns 204,
    # not 404. Callers running "delete then re-ingest" flows in a
    # loop don't have to special-case first-time-through.
    delete_policy_doc(db, doc_id)
    # P2 Day 4: also clean up the S3 object if S3 is configured.
    # Kept best-effort — if S3 is down, the DB row is already gone
    # and the S3 object becomes a sweep-later orphan rather than
    # blocking the delete. This is the "durable storage is a cache
    # of the source of truth for reads, not the write authority"
    # framing from P2_DESIGN.md sec 4 applied to the delete path.
    if s3_store.is_configured():
        try:
            s3_store.delete_raw_doc(doc_id)
        except Exception as exc:  # noqa: BLE001
            logger.warning("policy_doc_s3_delete_failed doc_id=%s error=%s", doc_id, exc)

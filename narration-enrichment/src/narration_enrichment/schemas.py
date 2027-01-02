"""
Request/response models for the batch + persistence endpoints (Week 2).
TransactionEnrichment (models.py) stays reserved for the one contract the
LLM itself must satisfy — these are purely API-shape models, same
separation-of-concerns idea as the Java project's DTOs vs entities.
"""

from datetime import datetime

from pydantic import BaseModel, Field


class BatchEnrichRequest(BaseModel):
    # Capped at 50 — a real bank statement could have hundreds of lines,
    # but an unbounded list here is an easy way for one request to burn an
    # entire day's API quota (see Week 2 notes on the free-tier limits).
    narrations: list[str] = Field(..., min_length=1, max_length=50)


class BatchItemResult(BaseModel):
    index: int
    narration: str
    success: bool
    merchant: str | None = None
    category: str | None = None
    transaction_type: str | None = None
    confidence: float | None = None
    error: str | None = None


class BatchEnrichResponse(BaseModel):
    total: int
    succeeded: int
    failed: int
    # §3-12 Walk 1 — how many items were served from an earlier
    # identical (post-normalization) item in the SAME batch: LLM calls
    # + rate-limiter slots + DB rows the dedup saved, made visible.
    deduped: int = 0
    results: list[BatchItemResult]


class EnrichmentRecordResponse(BaseModel):
    id: int
    narration: str
    merchant: str
    category: str
    transaction_type: str
    confidence: float
    created_at: datetime

    model_config = {"from_attributes": True}  # build directly from the SQLAlchemy object


class CategoryCount(BaseModel):
    category: str
    count: int


class StatsResponse(BaseModel):
    total_enrichments: int
    average_confidence: float | None
    category_breakdown: list[CategoryCount]
    # Read-only peek at the Week 4 rate limiter's current headroom — the
    # same numbers that determine whether the *next* /enrich call would
    # succeed or get a 429, without actually attempting one.
    rate_limit_remaining_this_minute: int
    rate_limit_remaining_today: int


# --- P2 policy endpoints -------------------------------------------------

class PolicyIngestRequest(BaseModel):
    # doc_id length-capped to match the DB column and to keep it
    # tractable as a URL segment for DELETE /policies/{doc_id}.
    doc_id: str = Field(..., min_length=1, max_length=64,
                        description="Stable caller-chosen id — same id + same content = no-op re-ingest.")
    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1,
                         description="Raw text of the policy doc (Markdown / plain text). See P2_DESIGN sec 1 for examples.")


class IngestAsyncResponse(BaseModel):
    """P4 Day 2 — the 202 (or 200-unchanged) body for
    POST /policies/ingest-async. `unchanged=True` only on the
    checksum fast-path where a DONE job for the same bytes already
    exists — same honest flag the sync route returns."""

    job_id: str
    doc_id: str
    status: str
    unchanged: bool = False


class IngestJobStatusResponse(BaseModel):
    """P4 Day 2 — GET /jobs/{job_id}. A thin projection of the
    ingest_jobs row; `content` is deliberately NOT echoed back
    (potentially large, and the caller already has it)."""

    model_config = {"from_attributes": True}

    job_id: str
    doc_id: str
    status: str
    attempts: int
    error: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None


class OpsLlmSurfaceStats(BaseModel):
    calls: int
    ok: int
    provider_down: int
    error: int
    p50_latency_ms: float | None = None
    p95_latency_ms: float | None = None
    prompt_tokens: int | None = None      # None = no priced calls, not zero usage
    completion_tokens: int | None = None
    # Walk 203 — provider-cache hits (Gemini implicit caching): how many of
    # prompt_tokens came discounted from the provider's OWN prompt cache.
    # None = provider reported nothing today, never a fake 0.
    cached_tokens: int | None = None
    # Walk 40 — prompt versions seen on this surface TODAY. None = this
    # surface's calls carry no version yet. Two entries in one day means
    # a prompt deploy happened mid-traffic — the bisect line.
    prompt_versions: list[str] | None = None


class OpsLlmBudget(BaseModel):
    daily_limit_usd: float
    spent_est_usd: float
    exceeded: bool


class OpsLlmResponse(BaseModel):
    """P7 Day 3 — GET /ops/llm: today's LLM traffic, per surface, plus
    the observe-and-shout budget line. Percentiles computed in Python
    over today's rows — honest at this volume, flagged for sketches/
    OTel at scale (P7_DESIGN §3)."""

    surfaces: dict[str, OpsLlmSurfaceStats]
    budget: OpsLlmBudget
    # Walk 40 — the registry's CURRENT versions (what is deployed now).
    # Compare against a surface's prompt_versions seen today.
    active_prompts: dict[str, str] = {}


class OpsVersionResponse(BaseModel):
    """GET /ops/version — walk 79: deploy identification. The FIRST question
    in any incident or post-deploy check is "which build is actually
    running?" — answered by the process itself, not by ssh+git. git_sha
    comes from the GIT_SHA env the deploy injects (honest default:
    "unknown" — a missing stamp is visible, never faked). started_at +
    uptime distinguish "new build" from "old process that never restarted"
    — the classic failed-rollout shape where the deploy succeeded but the
    process is still yesterday's."""

    app: str
    git_sha: str
    started_at: str  # ISO-8601 UTC
    uptime_seconds: float


class OpsBackfillResponse(BaseModel):
    """POST /ops/backfill-embeddings (walk 128) — the embed-outage repair
    lever. Counts are the honesty: `missing_before` vs `remaining` shows the
    dent this run made; `stopped_on_error` (exception class name, never the
    message) says the provider is still sick — stop pulling the lever."""

    missing_before: int
    attempted: int
    filled: int
    remaining: int
    stopped_on_error: str | None = None


class OpsCacheResponse(BaseModel):
    """GET /ops/cache — the semantic-cache hit-rate dashboard. In-process
    counters (reset on restart, single process), same scope as the rate
    limiter. `hit_rate` is None until the first lookup."""

    hits: int
    misses: int
    lookups: int
    hit_rate: float | None
    threshold: float
    # Walk 25 — freshness guards: reuse bounded by a TTL and busted by any
    # newer policy ingest. stale_skips counts misses where at least one
    # candidate was skipped as stale (freshness-caused, not novel-text).
    ttl_hours: float
    stale_skips: int
    # Walk 29 — the ops kill-switch (SEMANTIC_CACHE_ENABLED). false explains
    # a 0% hit-rate at a glance during an incident.
    enabled: bool


class DriftCategoryShare(BaseModel):
    category: str
    baseline_share: float
    current_share: float
    psi_contribution: float


class OpsDriftResponse(BaseModel):
    """Walk 41 — GET /ops/drift: PSI of the last-24h category
    distribution vs the preceding baseline window. verdict None =
    insufficient evidence (either window under min_rows) — the /stats
    rule, never a fake 'stable'."""

    baseline_rows: int
    current_rows: int
    min_rows: int
    baseline_days: int
    psi: float | None
    verdict: str | None  # stable | moderate | major | None
    thresholds: dict[str, float]
    categories: list[DriftCategoryShare]


class OpsInputDriftResponse(BaseModel):
    """Walk 133 — GET /ops/drift/input: INPUT-side drift via stored
    embedding centroids, judged as a z-score against the baseline's OWN
    day-to-day centroid wobble (self-calibrated — no corpus-specific magic
    distance threshold). verdict None = insufficient evidence OR a
    zero-variance baseline that cannot self-calibrate."""

    current_rows: int
    baseline_days_used: int
    min_rows: int
    centroid_distance: float | None
    baseline_mean_distance: float | None
    baseline_std_distance: float | None
    z_score: float | None
    verdict: str | None  # stable | moderate | major | None
    thresholds: dict[str, float]


class ShadowDisagreement(BaseModel):
    """One row where the candidate answered differently — the sample an
    operator eyeballs before trusting the aggregate rate."""

    narration: str
    primary_category: str
    primary_transaction_type: str
    shadow_category: str | None
    shadow_transaction_type: str | None


class OpsShadowResponse(BaseModel):
    """Walk 39 — GET /ops/shadow: today's shadow-experiment rollup, the
    number a model-rollout decision reads. Rates are None (no evidence
    yet), never a fake 0.0, when nothing compared today. confidence_delta
    is signed (shadow − primary): a systematically less-confident
    candidate shows up as a negative mean, not just a rate."""

    enabled: bool
    shadow_model: str | None
    runs_today: int
    compared: int          # outcome == ok (candidate produced an answer)
    errors: int            # candidate call failed — a result, not a gap
    agreement_rate: float | None          # category AND transaction_type
    category_agreement_rate: float | None
    avg_confidence_delta: float | None
    daily_cap: int
    cap_remaining: int
    disagreements: list[ShadowDisagreement]


class RecurringMerchant(BaseModel):
    """One recurring payee (business feature, §3-14). A frequency/cadence
    signal, NOT a spend signal — this platform's enrichment table has no
    amount column by design ("no tool sums money", P5)."""

    merchant: str
    # Walk 9 — the canonical grouping key ("swiggy" unites "Swiggy" +
    # "SWIGGY Ltd"); `merchant` stays a real spelling the user has seen.
    merchant_key: str
    occurrences: int
    first_seen: datetime
    last_seen: datetime
    span_days: float
    # None only for a single sighting (can't occur under the >=2 floor).
    avg_interval_days: float | None = None
    categories: list[str] = Field(default_factory=list)
    # A HINT, not a claim: enough sightings + a mean cadence in a weekly/
    # fortnightly/monthly band. True periodicity needs the gap-variance
    # (flagged in insights.py) — surfaced honestly rather than oversold.
    likely_subscription: bool


class RecurringInsightsResponse(BaseModel):
    """GET /insights/recurring — the recurring-payee / subscription view.
    `window_days` is None when the whole history was scanned."""

    min_occurrences: int
    window_days: int | None = None
    merchants: list[RecurringMerchant]


class StoppedRecurringMerchant(BaseModel):
    """One recurring payee gone quiet (Walk 6): the churned-subscription /
    failed-payment signal. `overdue_ratio` = days_since_last / its own mean
    cadence — 3.0 reads "three of its cycles have passed in silence"."""

    merchant: str
    merchant_key: str
    occurrences: int
    last_seen: datetime
    avg_interval_days: float
    days_since_last: float
    overdue_ratio: float
    categories: list[str] = Field(default_factory=list)
    was_likely_subscription: bool


class DuplicateChargeSignal(BaseModel):
    """One rhythm-break (Walk 32): a payee whose consecutive charges landed
    `gap_hours` apart while its own rhythm is `usual_interval_days`.
    `rhythm_break_ratio` = cadence ÷ gap (same unit) — 56.0 reads "this gap is
    56× tighter than this payee's normal rhythm"; the severity/sort key.
    A SIGNAL, not a confirmed duplicate — no amount column, by design."""

    merchant: str
    merchant_key: str
    occurrences: int
    usual_interval_days: float
    first_at: datetime
    second_at: datetime
    gap_hours: float
    rapid_pairs: int
    rhythm_break_ratio: float


class DuplicateChargesResponse(BaseModel):
    """GET /insights/duplicates — possible duplicate charges, sharpest
    rhythm-break first. Pure read, zero LLM spend."""

    window_hours: float
    min_cadence_days: float
    count: int
    signals: list[DuplicateChargeSignal]


class NewMerchantSignal(BaseModel):
    """Walk 44 — one never-seen-before payee. `occurrences` counts sightings
    so far (a brand-new payee charged 3× in 2 days is itself notable);
    identity is canonical (an old payee's new SPELLING is not a new payee)."""

    merchant: str
    merchant_key: str
    first_seen: datetime
    occurrences: int
    days_ago: float


class NewMerchantsResponse(BaseModel):
    """GET /insights/new — payees whose FIRST canonical sighting falls inside
    the window, newest first. `history_before_window=False` = the day-one
    guard fired: the account has no history older than the window, so "every
    payee is new" would be noise — the feed stays empty and honest."""

    window_days: float
    history_before_window: bool
    count: int
    signals: list[NewMerchantSignal]


class InsightsDigestResponse(BaseModel):
    """Walk 54 — GET /insights/digest: the four feeds composed for a home
    screen, one call. Sections are capped teasers (`per_section`, each
    feed keeps its own endpoint for the full list), keep their source
    feed's severity ordering, and carry the honesty flags along
    (`new_history_before_window` — a digest must not launder a
    day-one-guarded empty feed into a confident empty)."""

    per_section: int
    recurring_total: int
    recurring: list[RecurringMerchant]
    stopped_total: int
    stopped: list[StoppedRecurringMerchant]
    duplicates_total: int
    duplicates: list[DuplicateChargeSignal]
    new_history_before_window: bool
    new_total: int
    new: list[NewMerchantSignal]


class StoppedInsightsResponse(BaseModel):
    """GET /insights/stopped — recurring payees whose silence exceeds
    `overdue_factor` × their own cadence, most-overdue first."""

    min_occurrences: int
    overdue_factor: float
    merchants: list[StoppedRecurringMerchant]


class OpsIngestResponse(BaseModel):
    """P4 Day 5 — GET /ops/ingest. The backpressure dashboard:
    queue_depth is visible+in-flight on the work queue; dlq_depth is
    None (not 0) when no DLQ exists, so 'empty DLQ' and 'no DLQ' are
    distinguishable; jobs carries every status with explicit zeros;
    oldest_queued_age_seconds is the staleness headline — None on an
    empty QUEUED set."""

    queue_depth: int
    dlq_depth: int | None = None
    jobs: dict[str, int]
    oldest_queued_age_seconds: float | None = None


class PolicyIngestResponse(BaseModel):
    doc_id: str
    chunks_ingested: int
    unchanged: bool = Field(
        ...,
        description="true = same doc_id + same content as before, no embedding work done and no chunk row changed.",
    )
    checksum: str


class PolicyDocSummary(BaseModel):
    doc_id: str
    title: str
    source_uri: str | None
    chunk_count: int
    ingested_at: datetime

    model_config = {"from_attributes": True}


# --- P3 chat endpoints -----------------------------------------------------

class ChatSessionResponse(BaseModel):
    session_id: str
    created_at: datetime


class ChatMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000,
                         description="One user message. Trimmed silently on save.")


class ChatReply(BaseModel):
    """The response shape for POST /chat/{session_id}/message.

    `cited_*` are populated from GROUND TRUTH retrieval by the
    service layer, never from the LLM's own output — same rule as
    P2's `policy_citations` on TransactionEnrichment. On the Day-3
    stubbed path both lists are empty (no retrieval wired yet).
    """
    answer: str
    cited_enrichment_ids: list[int] = Field(default_factory=list)
    cited_policy_chunk_ids: list[int] = Field(default_factory=list)
    # P5 Day 3 — the earned tool-trail: the tools the service ACTUALLY
    # executed successfully for this reply, in call order, from the
    # executor's own record (never from anything the model claimed).
    tools_used: list[str] = Field(default_factory=list)
    # Walk 134 — the sufficiency gate's verdict for this reply:
    # "grounded" | "weak" | "empty" | "unknown" (see
    # retrieval_confidence.py). Surfaced so a client can badge
    # low-confidence answers instead of presenting every reply with
    # equal authority. None only on paths that never ran retrieval.
    retrieval_confidence: str | None = None


class KnowledgeGap(BaseModel):
    """Walk 138 — one mined gap: a question the corpus could not ground.
    `question` is the nearest preceding user turn (None only if the
    session history was somehow truncated); `verdict` is weak|empty."""
    question: str | None
    answer: str
    verdict: str
    session_id: str
    created_at: datetime


class OpsGapsResponse(BaseModel):
    """Walk 138 — GET /ops/gaps. verdict_counts covers ALL judged
    assistant turns (grounded/unknown included — the denominator that
    turns a gap count into a gap RATE); gaps lists only weak/empty."""
    verdict_counts: dict[str, int]
    gaps: list[KnowledgeGap]


class ChatTurnResponse(BaseModel):
    id: int
    role: str
    content: str
    created_at: datetime
    # Deliberately kept as raw JSON text — the shape ("list[int]" vs
    # "list[objects]") may evolve as citations grow richer; a
    # loose text field keeps old readers working when it does.
    retrieved_enrichment_ids: str | None = None
    retrieved_policy_chunk_ids: str | None = None

    model_config = {"from_attributes": True}


class ChatSessionHistory(BaseModel):
    session_id: str
    created_at: datetime
    last_active_at: datetime
    turns: list[ChatTurnResponse]


# --- P3 Day 5 eval-as-a-system --------------------------------------------

class EvalResultDetail(BaseModel):
    """One case's outcome from one run. Same shape whether it comes
    back from GET /eval/history?case_id=... or from a full run's
    detail listing."""

    case_id: str
    passed: bool
    expected: str      # JSON text, forwarded as-is
    actual: str        # JSON text, forwarded as-is
    latency_ms: int | None = None
    error: str | None = None
    run_started_at: datetime      # bubbled up via the JOIN so a
                                  # caller can build a timeline

    model_config = {"from_attributes": True}


class EvalCasePassRate(BaseModel):
    case_id: str
    passed: int
    total: int


class EvalHistoryResponse(BaseModel):
    """Either the per-case detail history (when case_id is passed)
    or the pass-rate rollup across every case (when it isn't). Two
    top-level lists rather than a discriminated union because
    consumers can render each independently without unwrapping."""

    per_case_rollup: list[EvalCasePassRate] = Field(default_factory=list)
    details: list[EvalResultDetail] = Field(default_factory=list)


# --- P6 disputes -----------------------------------------------------------

class DisputeCreateRequest(BaseModel):
    # enrichment_id optional: an "unrecognized transaction" claim may
    # reference a txn the user can't identify by id. claim_text capped
    # same as chat messages.
    enrichment_id: int | None = None
    claim_text: str = Field(..., min_length=5, max_length=2000,
                            description="The user's dispute, in their own words. Treated as DATA in every prompt (P6_DESIGN §8).")


class AgentStepResponse(BaseModel):
    step_index: int
    action: str
    tool_name: str | None = None
    tool_args: str | None = None        # JSON text, forwarded as-is
    observation: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class DisputeResponse(BaseModel):
    dispute_id: str
    status: str
    dispute_class: str | None = None
    claim_text: str
    enrichment_id: int | None = None
    escalation_reason: str | None = None
    rejection_reason: str | None = None
    proposal_json: str | None = None    # the typed ResolutionProposal, serialized
    llm_calls_used: int
    created_at: datetime
    resolved_at: datetime | None = None


class DisputeDetail(DisputeResponse):
    steps: list[AgentStepResponse] = Field(default_factory=list)


class DisputeRejectRequest(BaseModel):
    # A rejection without a reason is useless to the next human who
    # reads the dispute — and "reason required" is also what keeps
    # the reject route from being a one-click dismissal habit.
    reason: str = Field(..., min_length=3, max_length=1000)

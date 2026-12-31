"""
All environment-dependent knobs live here, in one place, read once at
startup. Nothing in the rest of the codebase should read os.environ
directly or hardcode a model name — that's exactly the "config commented
out, nobody knows what's actually running" problem from the Java project,
just in a new language.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # extra="ignore" because .env is a SHARED surface: the anthropic-course
    # track keeps its ANTHROPIC_API_KEY in this same (gitignored) file by
    # design, and this app must not refuse to boot over env vars that
    # belong to a different consumer. Live-caught 2026-11-12: the default
    # (forbid) made Settings() raise ValidationError on any machine whose
    # .env carried the course key — app startup AND test collection died.
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    gemini_api_key: str
    model_name: str = "gemini-3.6-flash"

    # Both of these are real production knobs, not decoration: a slow LLM
    # provider must not be allowed to hang a request forever, and a
    # malformed/unparseable output must fail after a bounded number of
    # attempts rather than retrying forever.
    #
    # 10.0 was the original guess and was too tight: a Week 2 eval run
    # against gemini-3.6-flash (a reasoning model, see Day 1's thinking-
    # token finding) measured a 33% timeout rate at 10s under real network
    # conditions. Raised to 20.0 based on that measurement, not a guess.
    request_timeout_seconds: float = 20.0
    max_retries: int = 3
    # §3-14 walk 51 — chat retrieval query-rewrite, OFF by default (the
    # Card-8 rule: a new path that adds an LLM call per message ships
    # dark). ON: one small extra call rewrites the user's question into
    # retrieval-friendly search text BEFORE embed/BM25; the PROMPT still
    # sees the original question — rewrite feeds retrieval only.
    chat_query_rewrite: bool = False
    # §3-14 walk 135 — rolling conversation summarization (the walk-78
    # eviction ladder's rung 2), OFF by default for the same Card-8
    # reason as the rewrite above: it adds at most one small LLM call
    # per message (only when the memory cap newly evicts turns). ON:
    # evicted turns are compressed into a per-session rolling summary
    # that rides the prompt ABOVE the recent-turns block, so a fact
    # from message #1 survives message #30 without resending 30 turns.
    chat_memory_summarize: bool = False
    # §3-14 walk 137 — MMR diversity pass on evidence retrieval. OFF by
    # default for a MEASURED reason, not just Card-8 caution: diversity
    # rerankers lower relevance on already-clean pools (2026 controlled
    # study) — flip only after eval/run_eval_retrieval.py --mmr shows
    # the win on this corpus. Zero LLM cost either way (pure math).
    retrieval_mmr: bool = False
    # §3-14 walk 200 — listwise-LLM rerank of the final top-k (the precision
    # rung walk 137 named). OFF by default: unlike MMR this costs a PRICED
    # call per retrieval, and 2026 benchmarks show reranking can raise
    # recall@10 while answer quality falls — flip only after
    # eval/run_eval_retrieval.py --rerank shows the win on this corpus.
    retrieval_rerank: bool = False
    # §3-14 walk 52 — closes H3's flagged "no TTL (product call)" with the
    # Card-8 default: 0 = disabled = the shipped-since-H3 behavior (keys
    # replay forever). >0 = the sweep purges keys older than this many
    # hours — after which the SAME key is a fresh request, not a replay:
    # that semantic change is exactly why the default stays off.
    idempotency_ttl_hours: float = 0.0
    # §3-14 walk 79 — deploy identification: CI/compose/the runsheet inject
    # GIT_SHA at build/deploy time; "unknown" is the honest default (a
    # missing stamp should be VISIBLE on /ops/version, never guessed).
    git_sha: str = "unknown"

    # SQLite by default — one file, zero setup, plenty for this project's
    # scale. A real multi-writer production deployment would reach for
    # Postgres here, but the repository pattern below doesn't change.
    database_url: str = "sqlite:///./narration_enrichment.db"

    # Week 4 — the exact free-tier limits Phase 1's eval measured live,
    # not a guess. Kept overridable via env for the day these numbers
    # change (a paid tier, a quota increase) without a code change.
    enrich_rate_limit_per_minute: int = 5
    enrich_rate_limit_per_day: int = 20

    # P2 Day 4 — S3 backing for raw policy docs. Empty string = S3
    # disabled (dev default); source_uri on new PolicyDoc rows will
    # be None. Any non-empty string turns on the S3 code path in
    # main.py's /policies/ingest and s3_store.py. Real bucket +
    # credentials are Rajat's per standing rule 3-2; this codebase
    # only wires boto3, never creates AWS resources.
    policy_s3_bucket: str = ""
    policy_s3_prefix: str = "policy-docs/"
    aws_region: str = "ap-south-1"

    # P4 Day 2 — async ingestion. Empty queue URL = in-memory queue
    # (dev/test default, zero AWS needed) — same gating pattern as
    # policy_s3_bucket above. A real SQS URL flips the backend on
    # Day 4; the URL itself comes from Rajat's Terraform (rule 3-2).
    ingest_queue_url: str = ""
    # Intake valve (P4_DESIGN.md §8): above this many QUEUED+PROCESSING
    # jobs the API refuses new async ingests with 429 + Retry-After
    # rather than promising work it can't run for hours. Generous
    # default — at ~8 min per 40-chunk doc on the free tier, 100 jobs
    # is already half a day of worker time.
    ingest_max_backlog: int = 100
    # P4 Day 3 — job-level retry budget. attempts counts CLAIMS (the
    # CAS increments it), so 3 means: first run + two retries, then
    # DEAD. Separate knob from the call-level tenacity retry inside
    # a single attempt — see P4_DESIGN.md §7 for why the two must
    # not be conflated.
    ingest_max_attempts: int = 3
    # How long the worker sleeps between polls when the queue came
    # back empty. Irrelevant under load (a non-empty receive loops
    # immediately); only sets idle-queue latency.
    worker_poll_interval_seconds: float = 2.0
    # P4 Day 5 — the recovery sweep's thresholds (P4_DESIGN.md §5/§10c).
    # stale QUEUED: older than this and still QUEUED means the
    # post-commit send was lost (crash window, queue outage) — re-send
    # the hint. Comfortably above normal claim latency so a healthy
    # queue never gets duplicate hints.
    sweep_stale_queued_seconds: float = 120.0
    # stale PROCESSING: the claim is older than this — the worker died
    # mid-job. Must exceed the queue's visibility timeout (900s in
    # infra/main.tf) or the sweep declares death on jobs whose message
    # SQS is still legitimately holding.
    sweep_stale_processing_seconds: float = 1800.0
    # How often the worker loop runs the sweep alongside its polling.
    sweep_interval_seconds: float = 60.0
    # P4 Day 5 — ops visibility. DLQ URL from infra/main.tf's output;
    # empty = no DLQ (in-memory queue), /ops/ingest reports null.
    ingest_dlq_url: str = ""

    # Hardening H2 — the circuit breaker on the generative boundary.
    # 5 consecutive whitelisted failures = the provider is down, not
    # unlucky (at 3 retry attempts per call, 5 calls is ~15 failed
    # wire attempts). 30s cooldown ≈ the shortest real outage worth
    # distinguishing from a blip; both overridable the day live data
    # says otherwise.
    breaker_failure_threshold: int = 5
    breaker_cooldown_seconds: float = 30.0

    # Hardening H4 — the sync path's in-flight cap. 8 concurrent
    # enrich/batch requests is already ~8× the 5/min quota's worth of
    # useful parallelism; anything beyond is threads held to be told
    # no slowly. Overridable the day a paid tier changes the math.
    enrich_max_in_flight: int = 8

    # P7 Day 3 — the daily LLM spend line the telemetry shouts across
    # (observe-and-shout; never blocks — see telemetry.py). Estimated
    # dollars from PRICE_TABLE, so treat it as a tripwire, not a bill.
    llm_daily_budget_usd: float = 1.0

    # Walk 39 — shadow-mode model evaluation on /enrich. Empty = off
    # (the default: zero behavior change, zero extra spend). A non-empty
    # candidate model gets called AFTER the primary succeeds, on the SAME
    # prompt inputs, post-response (BackgroundTasks) — the user's answer
    # is always the primary's; the candidate's goes to shadow_runs for
    # offline comparison. The safe way to evaluate a model change on real
    # traffic before routing anyone to it.
    shadow_model: str = ""
    # Deterministic sampling: hash(narration) % 100 < percent. Sticky —
    # the same narration always lands on the same side, so a drill is
    # reproducible and a bisect is possible.
    shadow_sample_percent: float = 100.0
    # Hard daily spend bound for the experiment. The shadow bypasses the
    # user rate limiter on purpose (an experiment must not eat user
    # quota slots), so it carries its OWN cap — and on the free tier the
    # experiment must stay smaller than the product.
    shadow_daily_cap: int = 10

    # Walk 127 — shadow_runs retention (days), purged by the worker sweep.
    # 0 (default) = keep forever (the shipped-since-walk-121 behavior);
    # the operator opts into deleting experiment history, never a default.
    shadow_retention_days: float = 0.0

    # Walk 41 — prediction-drift monitor (GET /ops/drift). Baseline =
    # this many days ending where the current 24h window begins. Below
    # min rows in EITHER window the verdict is None — "insufficient
    # evidence", never a fake "stable".
    drift_baseline_days: int = 7
    drift_min_rows: int = 20

    # P7 Day 4 — routing is data, not code. Empty = MODEL_NAME.
    model_enrich: str = ""
    model_chat: str = ""
    model_disputes: str = ""
    # One secondary model, one narrow trigger (primary attempt
    # exhausts as provider-down). Empty = fallback off. An OPEN
    # circuit never consults this — see model_router.py.
    fallback_model: str = ""


@lru_cache
def get_settings() -> Settings:
    # Cached so Settings() — which reads the environment and .env file —
    # only runs once per process, not once per request.
    return Settings()

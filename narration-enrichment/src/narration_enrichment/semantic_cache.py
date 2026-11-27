"""
Semantic response cache for /enrich — the cost + latency lever.

A near-identical narration we have ALREADY enriched should not cost a second
generative call. This reuses two things /enrich already has, so it adds almost
no infrastructure (§3-7):
  - the query embedding `_enrich_and_persist` already computes for RAG, and
  - the past `EnrichmentRecord`s (+ their stored embeddings) the RAG layer
    already persists.
No new table, no extra embedding call. A HIT returns the stored result and
skips retrieval, the rate limiter, the circuit breaker, and the LLM entirely.

Guardrails that make this prod-safe, not a footgun:
  - VERY high threshold (0.985): only near-identical text reuses an answer. A
    false hit = a WRONG enrichment served silently, so the bar is strict.
  - Source is successful persisted enrichments only (200s).
  - Degrade-not-fail: any lookup error is swallowed and counted as a miss — the
    normal LLM path then runs. The cache can never turn a 200 into a 500.
  - Embed outage (query_embedding=None) → no semantic match possible → miss.

Freshness guards (§3-14 walks 25 + 125):
  - TTL: a stored answer older than SEMANTIC_CACHE_TTL_HOURS (default 168 =
    7 days) is never reused. Taxonomy/world drift bound: however stable
    merchant/category mappings are, an answer can't outlive a week unexamined.
  - POLICY-VERSION BUST: a stored answer created BEFORE the newest policy
    ingest is never reused — a new policy may change what the right answer IS,
    and the cache must not keep serving the pre-policy world. Implemented as a
    timestamp comparison (record.created_at vs max(policy_docs.ingested_at)):
    zero schema change, and every ingest busts the whole cache implicitly —
    the corpus-version key the original design sketched, in its cheapest form.
    Cost honesty: one tiny MAX() query per lookup; eligible-candidate filtering
    happens in the same loop the similarity scan already runs.
  - PROMPT-VERSION BUST (walk 125 — the hole walk 122 opened): the enrich
    template is now a versioned artifact (sha256[:12], prompt_registry), and
    editing it changes what the right answer IS just like a policy ingest does.
    Each stored row carries the prompt_version that produced it; the caller
    passes the CURRENT version and any mismatch is ineligible. Rows from before
    the column existed are NULL = unknown provenance = also ineligible once a
    version is passed (deliberate over-invalidation — a one-time cache cold
    start costs a few LLM calls; a false hit serves a wrong answer silently).
    Callers that pass no version (offline analysis, old tests) skip the check.

Known limitations (flagged, not hidden):
  1. A hit does NOT reproduce `policy_citations` (retrieval is skipped). Near-
     identical narrations get the stored base classification; a policy-override
     case with materially different text won't clear the 0.985 bar anyway.
  2. Counters are in-process (reset on restart, single process) — same scope
     choice as the rate limiter.
"""

import json
import logging
import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from narration_enrichment.db import EnrichmentRecord, PolicyDoc, list_records_with_embeddings
from narration_enrichment.models import TransactionEnrichment
from narration_enrichment.rag import cosine_similarity

logger = logging.getLogger(__name__)

# Near-identical only. Tunable; revisit once there's real hit/miss data.
CACHE_SIMILARITY_THRESHOLD = 0.985

# Freshness bound for reusing a stored answer (hours). 0 or negative disables
# the TTL (useful in tests / offline analysis), mirroring the "knob with an
# honest default" pattern used across the module constants.
CACHE_TTL_HOURS = float(os.getenv("SEMANTIC_CACHE_TTL_HOURS", "168"))

# Ops kill-switch (walk 29). Every cache needs a no-deploy OFF lever: if a
# bad threshold / stale-data incident ever surfaces, flip this env var and
# restart — every request takes the normal LLM path again. Also what the
# test suite uses: mocked embeddings return the SAME vector for different
# texts, which makes cosine≈1.0 and would false-hit the cache (live-caught
# 2026-11-12 — six unrelated tests failed through exactly this). conftest
# defaults it off; the cache's own tests re-enable it explicitly.
CACHE_ENABLED = os.getenv("SEMANTIC_CACHE_ENABLED", "true").strip().lower() not in {
    "0", "false", "no", "off",
}

_stats = {"hits": 0, "misses": 0, "stale_skips": 0}


def _reconstruct(record: EnrichmentRecord) -> TransactionEnrichment:
    # policy_citations left as the default [] — a cache hit skips policy
    # retrieval (see module docstring, limitation 1).
    return TransactionEnrichment(
        merchant=record.merchant,
        category=record.category,
        transaction_type=record.transaction_type,
        confidence=record.confidence,
    )


def lookup(
    db: Session,
    query_embedding: list[float] | None,
    *,
    threshold: float = CACHE_SIMILARITY_THRESHOLD,
    prompt_version: str | None = None,
) -> tuple[TransactionEnrichment, float] | None:
    """Return (cached_result, similarity) for a near-identical past narration,
    or None (a miss — the caller proceeds to the normal LLM path). Never raises."""
    if not CACHE_ENABLED:
        # Disabled = every lookup is an honest miss; /ops/cache shows
        # enabled=false so a 0% hit-rate explains itself.
        _stats["misses"] += 1
        return None
    if query_embedding is None:
        _stats["misses"] += 1
        return None
    try:
        now = datetime.now(timezone.utc)
        ttl_floor = now - timedelta(hours=CACHE_TTL_HOURS) if CACHE_TTL_HOURS > 0 else None
        # Policy-version bust: anything stored before the newest policy
        # ingest reflects the PRE-policy world — ineligible for reuse.
        latest_policy_at = db.query(func.max(PolicyDoc.ingested_at)).scalar()

        best_score = -1.0
        best: EnrichmentRecord | None = None
        stale_seen = False
        for record in list_records_with_embeddings(db):
            # Cheapest check first (one string compare, no datetime math, no
            # cosine): an answer produced under a different enrich prompt —
            # or under an unknown one (NULL, pre-walk-125 rows) — is stale.
            if prompt_version is not None and record.prompt_version != prompt_version:
                stale_seen = True
                continue
            created = record.created_at
            if created is not None and created.tzinfo is None:
                # SQLite hands back naive datetimes for tz-aware writes.
                created = created.replace(tzinfo=timezone.utc)
            if created is not None:
                if ttl_floor is not None and created < ttl_floor:
                    stale_seen = True
                    continue
                if latest_policy_at is not None:
                    policy_at = latest_policy_at
                    if policy_at.tzinfo is None:
                        policy_at = policy_at.replace(tzinfo=timezone.utc)
                    if created < policy_at:
                        stale_seen = True
                        continue
            score = cosine_similarity(query_embedding, json.loads(record.embedding))
            if score > best_score:
                best_score, best = score, record
        if best is not None and best_score >= threshold:
            _stats["hits"] += 1
            return _reconstruct(best), best_score
        if stale_seen:
            # Visibility for ops: misses caused (at least partly) by
            # freshness guards, not by genuinely novel text.
            _stats["stale_skips"] += 1
        _stats["misses"] += 1
        return None
    except Exception as exc:  # noqa: BLE001 - degrade, never fail the request
        logger.warning("semantic_cache_lookup_failed error=%s", exc)
        _stats["misses"] += 1
        return None


def get_stats() -> dict:
    hits, misses = _stats["hits"], _stats["misses"]
    total = hits + misses
    return {
        "hits": hits,
        "misses": misses,
        "lookups": total,
        "hit_rate": (hits / total) if total else None,
        "threshold": CACHE_SIMILARITY_THRESHOLD,
        "ttl_hours": CACHE_TTL_HOURS,
        "stale_skips": _stats["stale_skips"],
        "enabled": CACHE_ENABLED,
    }


def reset_stats() -> None:
    """Test + ops reset (mirrors the circuit breaker's test reset)."""
    _stats["hits"] = 0
    _stats["misses"] = 0
    _stats["stale_skips"] = 0

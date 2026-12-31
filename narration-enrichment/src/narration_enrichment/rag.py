"""
Week 3 — Retrieval-Augmented Generation.

The problem this solves: Day 2/3 relies entirely on the model's own
training knowledge to classify a merchant. That's fine for household
names (Swiggy, Amazon) but has two real failure modes Phase 1's eval
already surfaced:
  1. Consistency — the same merchant can land in a different category on
     different calls, since nothing forces the model to agree with its
     own past answers.
  2. Local/unusual merchants the model was never trained on well.

The fix doesn't need a vector database or a second LLM provider: this
project already persists every enrichment (Phase 2). That history IS a
knowledge base. This module embeds narrations, stores the embeddings
alongside the row that was already being saved, and retrieves the most
similar past examples to include as few-shot context on the next call —
so the system gets more consistent the more it's used, not because the
model changed, but because it's shown its own past decisions.
"""

import json
import logging
import math

from google.genai.errors import APIError
from sqlalchemy.orm import Session
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from narration_enrichment.config import get_settings
from narration_enrichment.db import (
    EnrichmentRecord,
    PolicyChunk,
    list_policy_chunks_with_embeddings,
    list_records_with_embeddings,
)

logger = logging.getLogger(__name__)

_settings = get_settings()

EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIMENSIONS = 256  # a fraction of the model's full 3072 — plenty
# for short, formulaic bank narrations, and 12x cheaper to store/compare.

TOP_K = 3
# Cosine similarity floor below which a "similar" example is actually just
# noise — including it would make the prompt worse, not better. Chosen by
# eye against real narrations, not derived; worth revisiting once there's
# enough real usage data to tune it properly.
MIN_SIMILARITY = 0.70

# P2 Day 5 — policy-chunk retrieval floor is a shade lower than the past-
# narration floor. Policy excerpts are shorter and more abstract, so the
# cosine score is inherently a bit lower even when a chunk is clearly
# relevant. Revisit alongside MIN_SIMILARITY once the Day-6 eval extension
# gives us numbers to tune with.
POLICY_MIN_SIMILARITY = 0.65
POLICY_TOP_K = 3

_TRANSIENT_CODES = {429, 503, 504}


def _is_transient(exc: BaseException) -> bool:
    # Same check as service.py's _is_transient_provider_error, duplicated
    # rather than imported: embedding calls hit the same transient-error
    # family, but this module has no reason to depend on service.py, and
    # the two retry policies are allowed to diverge later without coupling.
    if isinstance(exc, APIError) and exc.code in _TRANSIENT_CODES:
        return True
    cause = exc.__cause__
    return isinstance(cause, APIError) and cause.code in _TRANSIENT_CODES


@retry(
    retry=retry_if_exception(_is_transient),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    reraise=True,
)
def embed_text(raw_client, text: str, task_type: str) -> list[float]:
    # task_type matters: Gemini's embedding model optimizes DOCUMENT
    # embeddings (what gets stored) differently from QUERY embeddings
    # (what a new narration is embedded as before searching) — this is
    # asymmetric retrieval, not a detail you can skip and still get good
    # similarity scores.
    from google.genai import types

    response = raw_client.models.embed_content(
        model=EMBEDDING_MODEL,
        contents=text,
        config=types.EmbedContentConfig(
            output_dimensionality=EMBEDDING_DIMENSIONS,
            task_type=task_type,
        ),
    )
    return response.embeddings[0].values


def cosine_similarity(a: list[float], b: list[float]) -> float:
    # Pure Python on purpose — 256 floats, a few dozen to a few hundred
    # comparisons at this project's scale. Not worth a numpy dependency
    # for one function; would be a different call at real scale.
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def find_similar_examples(
    db: Session, query_embedding: list[float], top_k: int = TOP_K, min_similarity: float = MIN_SIMILARITY
) -> list[EnrichmentRecord]:
    candidates = list_records_with_embeddings(db)
    scored = []
    for record in candidates:
        record_embedding = json.loads(record.embedding)
        similarity = cosine_similarity(query_embedding, record_embedding)
        if similarity >= min_similarity:
            scored.append((similarity, record))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [record for _similarity, record in scored[:top_k]]


def build_context_block(examples: list[EnrichmentRecord]) -> str | None:
    # Cold-start / no-match case: if nothing similar enough exists yet
    # (empty database, or a genuinely novel narration), there is nothing
    # honest to retrieve — fall back to the plain Day 3 prompt rather than
    # forcing in irrelevant examples.
    if not examples:
        return None

    lines = ["Here is how similar past narrations were classified:"]
    for record in examples:
        lines.append(
            f'- "{record.narration}" -> merchant="{record.merchant}", '
            f'category="{record.category}", transaction_type="{record.transaction_type}"'
        )
    lines.append("Use these as guidance for consistency, but judge the new narration on its own merits.")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# P2 Day 5 — policy-chunk retrieval (parallel to past-narration retrieval)
# ---------------------------------------------------------------------------


def retrieve_policy_chunks(
    db: Session,
    query_embedding: list[float],
    top_k: int = POLICY_TOP_K,
    min_similarity: float = POLICY_MIN_SIMILARITY,
) -> list[tuple[float, PolicyChunk]]:
    """Top-K policy chunks above the similarity floor for this narration.

    Returns (score, chunk) tuples so the caller can:
    1. label them by similarity in the prompt if it wants, and
    2. populate `policy_citations` on the response with the exact
       score at retrieval time — that's what makes citations
       *earned*, not decorative (P2_DESIGN §6).

    Same shape as `find_similar_examples` for past narrations, so
    the read path across both stores stays symmetric. Note: NO
    embedding call happens here — the caller passes in an already-
    embedded query so one narration only pays for one embedding
    call regardless of how many retrieval targets are searched.
    """
    candidates = list_policy_chunks_with_embeddings(db)
    scored: list[tuple[float, PolicyChunk]] = []
    for chunk in candidates:
        chunk_embedding = json.loads(chunk.embedding)
        similarity = cosine_similarity(query_embedding, chunk_embedding)
        if similarity >= min_similarity:
            scored.append((similarity, chunk))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return scored[:top_k]


# ---------------------------------------------------------------------------
# P7 Day 2 — hybrid retrieval: dense + BM25, fused by RRF
# ---------------------------------------------------------------------------
#
# The dense-only functions above stay untouched (their tests pin the
# cosine semantics); these hybrids are what the request paths now call.
# Floors apply to the DENSE channel only — a BM25 floor across corpora
# is meaningless (unbounded, corpus-dependent scale); the lexical
# channel's entry bar is score > 0, i.e. actual term overlap.
# `query_embedding=None` is NOT an error: it is the embed-outage
# degrade path, and the lexical channel alone still retrieves — the
# availability upgrade this day exists for, alongside the exact-token
# blind-spot fix.


# ---------------------------------------------------------------------------
# Walk 137 — MMR diversity selection (ships OFF, eval-gated)
# ---------------------------------------------------------------------------
# Cosine top-k over-selects near-duplicates: five "UPI/.../Swiggy" rows
# crowd out the one differently-shaped example that would actually teach
# the model something (the recurring-payee corpus makes this REAL here —
# a frequent merchant's history is dozens of near-identical narrations).
# MMR (maximal marginal relevance) greedily picks items balancing query
# relevance against similarity to what's already picked:
#     score(d) = λ·sim(q,d) − (1−λ)·max_{s∈selected} sim(d,s)
# THE HONEST CAVEAT (why the flag defaults OFF): a 2026 controlled study
# found classical diversifiers LOWER relevance on already-clean pools —
# diversity is a property your corpus earns, not a free win. Flip
# RETRIEVAL_MMR only after eval/run_eval_retrieval.py --mmr shows the
# recall win on THIS corpus (the walk-51/63 eval-gated-adoption posture).

# λ=0.5 (the classic MMR paper's balanced setting, LangChain's default) —
# NOT 0.7, and that was measured, not guessed: at 0.7 an exact duplicate
# of an already-picked item scores 0.7s − 0.3·1.0, which still BEATS a
# moderately-relevant novel item for any realistic s — the diversifier
# that never diversifies. At 0.5 a true twin goes negative (0.5s − 0.5)
# and genuinely novel candidates win the slot.
MMR_LAMBDA = 0.5       # 1.0 = pure relevance (MMR disappears); 0.0 = pure novelty
MMR_POOL_FACTOR = 3    # MMR selects top_k from a pool of top_k × this


def mmr_select(
    query_embedding: list[float],
    candidates: list[tuple[int, list[float]]],
    k: int,
    lambda_weight: float = MMR_LAMBDA,
) -> list[int]:
    """Greedy MMR over (id, embedding) candidates; returns ids in
    selection order. Pure arithmetic — no DB, no model."""
    remaining = {
        cid: (emb, cosine_similarity(query_embedding, emb)) for cid, emb in candidates
    }
    selected: list[int] = []
    selected_embs: list[list[float]] = []
    while remaining and len(selected) < k:
        best_id, best_score = None, None
        for cid, (emb, relevance) in remaining.items():
            redundancy = max(
                (cosine_similarity(emb, s) for s in selected_embs), default=0.0
            )
            score = lambda_weight * relevance - (1.0 - lambda_weight) * redundancy
            if best_score is None or score > best_score:
                best_id, best_score = cid, score
        selected.append(best_id)
        selected_embs.append(remaining.pop(best_id)[0])
    return selected


def _hybrid_rank(dense_ranked_ids, lexical_ranked_ids, top_k):
    from narration_enrichment.bm25 import rrf_fuse

    fused = rrf_fuse([dense_ranked_ids, lexical_ranked_ids])
    ranked = sorted(fused.items(), key=lambda kv: kv[1], reverse=True)
    return ranked[:top_k]  # [(id, fused_score)]


def hybrid_find_similar_examples(
    db: Session,
    query_text: str,
    query_embedding: list[float] | None,
    top_k: int = TOP_K,
    min_similarity: float = MIN_SIMILARITY,
) -> list[EnrichmentRecord]:
    from narration_enrichment.bm25 import BM25
    from narration_enrichment.db import list_all_enrichment_records

    # Lexical corpus is WIDER than the dense one on purpose: rows saved
    # during an embed outage (embedding=None) are invisible to cosine
    # forever, but BM25 can still find them by their tokens.
    lexical_candidates = list_all_enrichment_records(db)
    by_id = {r.id: r for r in lexical_candidates}

    dense_ranked = [
        r.id for r in find_similar_examples(db, query_embedding, top_k=top_k, min_similarity=min_similarity)
    ] if query_embedding is not None else []

    lexical_ranked: list[int] = []
    if lexical_candidates:
        bm25 = BM25([r.narration for r in lexical_candidates])
        scored = [
            (s, r.id) for s, r in zip(bm25.scores(query_text), lexical_candidates) if s > 0
        ]
        scored.sort(key=lambda pair: pair[0], reverse=True)
        lexical_ranked = [rid for _s, rid in scored[:top_k]]

    # Walk 137 — optional MMR diversity pass over a wider fused pool.
    # Requirements to engage: the flag, a live query embedding (novelty
    # is measured in embedding space), AND every pool row carrying an
    # embedding — a mixed pool (BM25-resurrected outage rows) falls back
    # to the legacy ranking wholesale, because silently dropping an
    # unjudgeable row would undo the resurrection story, and outage
    # recovery is the worst moment to change ranking behavior.
    if _settings.retrieval_mmr and query_embedding is not None:
        # The dense arm must also see the wider pool, or RRF would feed
        # MMR only dense-rank ≤ top_k candidates.
        wide_dense = [
            r.id for r in find_similar_examples(
                db, query_embedding,
                top_k=top_k * MMR_POOL_FACTOR, min_similarity=min_similarity,
            )
        ]
        wide_lexical: list[int] = []
        if lexical_candidates:
            wide_lexical = [rid for _s, rid in scored[: top_k * MMR_POOL_FACTOR]]
        pool = [
            by_id[rid]
            for rid, _score in _hybrid_rank(wide_dense, wide_lexical, top_k * MMR_POOL_FACTOR)
        ]
        if pool and all(r.embedding is not None for r in pool):
            picked = mmr_select(
                query_embedding,
                [(r.id, json.loads(r.embedding)) for r in pool],
                k=top_k,
            )
            return _maybe_rerank(query_text, [by_id[rid] for rid in picked])
        logger.info("mmr_skipped_mixed_pool pool=%d", len(pool))

    return _maybe_rerank(
        query_text,
        [by_id[rid] for rid, _score in _hybrid_rank(dense_ranked, lexical_ranked, top_k)],
    )


def _maybe_rerank(query_text: str, records: list[EnrichmentRecord]) -> list[EnrichmentRecord]:
    # Walk 200 — optional PRECISION stage (the rung walk 137 named): one
    # listwise LLM call re-orders the final top-k. OFF by default — a priced
    # per-query call must first win eval/run_eval_retrieval.py --rerank on
    # THIS corpus (2026 benchmarks: reranking can raise recall@10 while
    # answer quality FALLS — adoption is eval-gated, not blog-gated).
    # Degrade-not-fail: any reranker failure keeps the fused order.
    if not _settings.retrieval_rerank or len(records) < 2:
        return records
    from narration_enrichment.reranker import llm_rerank

    order = llm_rerank(query_text, [(r.id, r.narration) for r in records])
    if order is None:
        return records
    rec_by_id = {r.id: r for r in records}
    return [rec_by_id[rid] for rid in order]


def hybrid_retrieve_policy_chunks(
    db: Session,
    query_text: str,
    query_embedding: list[float] | None,
    top_k: int = POLICY_TOP_K,
    min_similarity: float = POLICY_MIN_SIMILARITY,
) -> list[tuple[float, PolicyChunk]]:
    """Same fusion for the policy corpus. Returns (fused_score, chunk)
    so the earned-citations contract keeps carrying the score that
    actually chose the chunk — which, post-P7, is the RRF value, not a
    raw cosine. Callers that populate `Citation.similarity_score` now
    record the fused ranking's own number."""
    from narration_enrichment.bm25 import BM25

    candidates = list_policy_chunks_with_embeddings(db)
    by_id = {c.id: c for c in candidates}

    dense_ranked = [
        c.id for _s, c in retrieve_policy_chunks(db, query_embedding, top_k=top_k, min_similarity=min_similarity)
    ] if query_embedding is not None else []

    lexical_ranked: list[int] = []
    if candidates:
        # Walk 132: BM25 indexes header+content so a query naming the DOC
        # ("corporate card policy…") can reach a chunk whose body never says
        # it. content itself stays raw; pre-132 rows have header=None and
        # behave exactly as before (honestly unenriched until re-ingest).
        bm25 = BM25([(c.context_header or "") + c.content for c in candidates])
        scored = [
            (s, c.id) for s, c in zip(bm25.scores(query_text), candidates) if s > 0
        ]
        scored.sort(key=lambda pair: pair[0], reverse=True)
        lexical_ranked = [cid for _s, cid in scored[:top_k]]

    return [(score, by_id[cid]) for cid, score in _hybrid_rank(dense_ranked, lexical_ranked, top_k)]


def build_policy_context_block(
    scored_chunks: list[tuple[float, PolicyChunk]],
) -> str | None:
    """Format policy chunks into a labeled prompt block.

    Deliberately distinct label from the past-narration block —
    prompt-engineering-wise these are different signals: past
    narrations are *evidence*, policy chunks are *rules*. The model
    should treat a policy override as authoritative and past
    classifications as guidance. Making the labels different is one
    lever we have to nudge that.
    """
    if not scored_chunks:
        return None

    lines = ["Applicable policy excerpts from trusted policy docs:"]
    for _score, chunk in scored_chunks:
        lines.append(
            f'- [doc_id={chunk.doc_id}, chunk {chunk.chunk_index}]: "{chunk.content}"'
        )
    lines.append(
        "Treat these as rules, not just suggestions — if a policy applies, prefer it over your default classification."
    )
    return "\n".join(lines)

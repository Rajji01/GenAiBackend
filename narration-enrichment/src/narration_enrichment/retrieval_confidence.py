"""
§3-14 Walk 134 — retrieval sufficiency gate (selective answering).

The problem (ICLR-2025 "sufficient context" finding, CRAG's premise):
when retrieval comes back thin or off-topic, LLMs HALLUCINATE more
than they abstain — the model pattern-completes an answer from
whatever junk landed in the prompt. Our earned-citations rule caps
the damage (a fabricated answer ships with an EMPTY citation list),
but the answer TEXT itself can still confidently invent things.

The fix, kept honest and cheap (zero extra LLM spend):

1. CLASSIFY the retrieval result with signals we already have —
   deliberately NO new tunable threshold. Every vendor paper admits
   confidence thresholds "need per-system tuning" (a magic number);
   instead we reuse the two dense floors the corpus already shipped
   with (CHAT_MIN_SIMILARITY / CHAT_POLICY_MIN_SIMILARITY):

     grounded — at least one retrieved item clears its channel's
                dense floor: the SEMANTIC channel endorsed it.
     weak     — items were retrieved but none clears a floor: they
                entered via BM25 token overlap only (or carry no
                embedding at all). Surface-keyword match, meaning
                unverified — CRAG's "ambiguous" bucket, derived
                structurally instead of scored by a model.
     empty    — both channels returned nothing.
     unknown  — the query could not be embedded (embed outage):
                strength is UNJUDGEABLE. Reported as unknown, never
                faked as weak or grounded — the W123/W133 rule
                (verdict None beats a manufactured verdict).

2. INSTRUCT-TO-ABSTAIN, never block: weak/empty prepend an explicit
   abstention block to the prompt. The evidence stays IN the prompt
   (the model may still legitimately answer from conversation memory
   or a tool result — count-questions don't need retrieval at all),
   but guessing from off-topic context is explicitly forbidden.
   `unknown` gets NO abstain block on purpose: BM25 overlap during
   an embed outage is a real signal, and biasing every outage toward
   "I don't know" would turn a degrade path into a quality cliff.

3. SURFACE the verdict: `ChatReply.retrieval_confidence` carries it
   to the client (a UI can badge low-confidence answers) and the SSE
   retrieval event carries it to a watching operator.

Pure module: classification is arithmetic over precomputed signals;
the only heavy import (cosine) is late, inside `top_similarity`, so
the module itself imports clean anywhere.
"""

from __future__ import annotations

import json

GROUNDED = "grounded"
WEAK = "weak"
EMPTY = "empty"
UNKNOWN = "unknown"


def top_similarity(
    query_embedding: list[float] | None,
    embedding_jsons: list[str | None],
) -> float | None:
    """Max cosine between the query and the given stored-embedding JSON
    strings. Returns None when nothing is comparable: no query embedding,
    or every row lacks one (rows saved during an embed outage carry
    embedding=None — their semantic strength is honestly unknowable, so
    they are EXCLUDED from the max rather than scored 0).

    Cheap by construction: runs over the ≤2×TOP_K rows that were
    actually retrieved, never over the corpus.
    """
    if query_embedding is None:
        return None
    from narration_enrichment.rag import cosine_similarity  # late: keeps module import light

    best: float | None = None
    for raw in embedding_jsons:
        if raw is None:
            continue
        sim = cosine_similarity(query_embedding, json.loads(raw))
        if best is None or sim > best:
            best = sim
    return best


def assess(
    *,
    embed_available: bool,
    evidence_count: int,
    policy_count: int,
    evidence_top_sim: float | None,
    policy_top_sim: float | None,
    evidence_floor: float,
    policy_floor: float,
) -> str:
    """Classify one retrieval result. Pure arithmetic — see module
    docstring for the four verdicts and why there is no new threshold.

    Order matters: emptiness is judged BEFORE embed availability —
    "both channels searched and found nothing" is true regardless of
    whether the dense channel was alive (BM25 ran either way).
    """
    if evidence_count == 0 and policy_count == 0:
        return EMPTY
    if not embed_available:
        return UNKNOWN
    if evidence_top_sim is not None and evidence_top_sim >= evidence_floor:
        return GROUNDED
    if policy_top_sim is not None and policy_top_sim >= policy_floor:
        return GROUNDED
    return WEAK


# The abstention blocks. Framed as INSTRUCTIONS (they are ours), unlike
# evidence/tool blocks which are framed as data. "Unless the
# conversation history or a tool result clearly contains the answer"
# keeps the two legitimate non-retrieval answer paths open.
_WEAK_BLOCK = (
    "RETRIEVAL CONFIDENCE: LOW. The retrieved items above matched the "
    "question only on surface keywords, not on meaning — they may be "
    "unrelated. Unless the conversation history or a tool result clearly "
    "contains the answer, say plainly that you don't have that "
    "information. Do not guess or extrapolate from unrelated records."
)

_EMPTY_BLOCK = (
    "RETRIEVAL CONFIDENCE: NO MATCHES. Nothing in the stored records or "
    "policies matched this question. Unless the conversation history or "
    "a tool result clearly contains the answer, say plainly that you "
    "don't have that information. Do not guess."
)


def abstain_block(verdict: str) -> str | None:
    """The prompt block for a verdict, or None when the prompt should
    stay unchanged (grounded: retrieval vouches for itself; unknown:
    see module docstring — don't turn a degrade path into a cliff)."""
    if verdict == WEAK:
        return _WEAK_BLOCK
    if verdict == EMPTY:
        return _EMPTY_BLOCK
    return None

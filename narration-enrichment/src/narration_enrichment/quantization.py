"""
Embedding quantization (§3-14 walk 131) — binary + int8, with two-stage rescore.

WHY (the 2025 production pattern): float32 embeddings are 4 bytes/dim. At this
project's 256 dims that is 1 KiB per vector — fine for hundreds of rows, brutal
at millions (1M vectors = ~1 GiB RAM just for the corpus). The industry answer
(Qdrant/Vespa/Weaviate internals, MongoDB/Azure guidance, 2025) is QUANTIZE:

  - int8: 4x smaller, near-lossless for ranking — and for COSINE specifically,
    the per-vector scale factor cancels out entirely (cosine(s_a*a, s_b*b) ==
    cosine(a, b)), so int8 cosine needs no de-quantization at all.
  - binary (1 bit/dim = the sign): 32x smaller, and similarity becomes a
    Hamming distance — XOR + popcount, the cheapest comparison a CPU can do.
    Lossy on its own; production never serves it raw.

THE PATTERN THAT MAKES BINARY SAFE — two-stage retrieval ("search on binary,
rank on float"): coarse-scan the whole corpus on binary codes, keep an
OVERSAMPLED shortlist (k x oversample), then rescore just the shortlist with
full-precision cosine. Recall is lost only when a true top-k vector falls
outside the oversampled shortlist — measured, not assumed, by
eval/run_bench_quantization.py (free, no network, runs on stored embeddings
or a seeded synthetic corpus).

HONEST SCOPE (§3-7, recorded so it isn't re-litigated): this module is NOT
wired into rag.py or the semantic cache. At this project's row count (hundreds)
the float32 scan is already microseconds; the quantized path would add code for
no measurable win. The wire-in trigger is named: corpus ~100k+ vectors, or the
cache-scan showing up in p95. Until then this is the scale rung, built and
MEASURED (the bench), the way the estimation drills keep arithmetic honest.

Pure Python on purpose (rag.py's own rule): ints with .bit_count() give native
popcount; no numpy for one module.
"""

from __future__ import annotations

import math

# --- binary codes -------------------------------------------------------------


def pack_binary(vec: list[float]) -> int:
    """Sign bit per dimension, packed into ONE Python int (bit i = vec[i] > 0).
    256 dims -> a 256-bit int -> 32 bytes. A Python int's XOR + bit_count()
    compiles to word-wide ops — the popcount trick without numpy."""
    code = 0
    for i, x in enumerate(vec):
        if x > 0:
            code |= 1 << i
    return code


def hamming_distance(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def binary_similarity(a: int, b: int, dims: int) -> float:
    """Map Hamming agreement onto [-1, 1] (the cosine of the sign vectors):
    all bits equal -> 1.0, all bits flipped -> -1.0. Comparable SHAPE to
    cosine, not the same value — which is exactly why stage 2 rescores."""
    return 1.0 - 2.0 * hamming_distance(a, b) / dims


# --- int8 codes ---------------------------------------------------------------


def quantize_int8(vec: list[float]) -> list[int]:
    """Symmetric per-vector scaling to [-127, 127]. The scale factor is
    deliberately NOT returned: cosine is scale-invariant, so for ranking by
    cosine the quantized ints alone carry everything (the interview beat —
    dot products would need the scales back; cosine does not)."""
    peak = max((abs(x) for x in vec), default=0.0)
    if peak == 0.0:
        return [0] * len(vec)
    s = 127.0 / peak
    return [round(x * s) for x in vec]


def int8_cosine(a: list[int], b: list[int]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


# --- two-stage search ---------------------------------------------------------


def two_stage_top_k(
    query: list[float],
    corpus: list[tuple[object, list[float], int]],
    *,
    k: int,
    oversample: int = 4,
) -> list[tuple[object, float]]:
    """Stage 1: coarse-rank the WHOLE corpus by Hamming distance on binary
    codes (cheap). Stage 2: exact float32 cosine on only the top k*oversample
    survivors. Returns [(key, exact_cosine)] best-first, ties broken stably.

    corpus rows: (key, float_vector, packed_binary_code)."""
    from narration_enrichment.rag import cosine_similarity

    q_code = pack_binary(query)
    shortlist = sorted(corpus, key=lambda row: hamming_distance(q_code, row[2]))[
        : max(k * oversample, k)
    ]
    rescored = [(key, cosine_similarity(query, vec)) for key, vec, _ in shortlist]
    rescored.sort(key=lambda t: -t[1])
    return rescored[:k]


def memory_bytes(dims: int, scheme: str) -> int:
    """The arithmetic the cost conversation stands on (per vector)."""
    return {"float32": dims * 4, "int8": dims, "binary": (dims + 7) // 8}[scheme]

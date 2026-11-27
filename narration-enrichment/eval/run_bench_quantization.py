"""
Quantization bench (§3-14 walk 131) — FREE, no network, no API key.

Measures what the vendor blogs only claim: on THIS corpus (stored enrichment
embeddings if present, else a seeded synthetic corpus), how much recall does
each quantization scheme keep, at what memory cost?

  - exact:   float32 cosine over everything (the truth being approximated)
  - int8:    cosine on int8 codes (scale cancels — ranking-only, 4x smaller)
  - binary:  RAW Hamming ranking (what you'd get WITHOUT rescoring — shown to
             prove why nobody serves it raw)
  - 2-stage: binary coarse-scan -> k*oversample shortlist -> exact rescore
             (the production pattern: "search on binary, rank on float")

Usage:
    uv run python eval/run_bench_quantization.py                # synthetic 2000x256
    uv run python eval/run_bench_quantization.py --db           # stored embeddings
    uv run python eval/run_bench_quantization.py --oversample 2

Recall@k here = |approx_top_k ∩ exact_top_k| / k, macro-averaged over queries.
Synthetic corpus is seeded — the run is reproducible, not cherry-picked (§3-6).
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

# The bench never calls a provider, but importing rag pulls db -> Settings,
# which REQUIRES a key at import time (bug-bank #2's class — this machine's
# .env keeps GEMINI_API_KEY commented out). Same fix as tests/conftest.py:
# a placeholder that is never sent anywhere.
os.environ.setdefault("GEMINI_API_KEY", "bench-placeholder-never-sent")

from narration_enrichment.quantization import (  # noqa: E402
    binary_similarity,
    int8_cosine,
    memory_bytes,
    pack_binary,
    quantize_int8,
    two_stage_top_k,
)
from narration_enrichment.rag import cosine_similarity  # noqa: E402

K = 10
DIMS = 256


def synthetic_corpus(n: int, dims: int, seed: int = 42) -> list[list[float]]:
    """Clustered, not uniform: real embedding spaces have neighborhoods, and
    recall questions are only interesting when near-neighbors exist. 20
    cluster centers, points = center + noise."""
    rng = random.Random(seed)
    centers = [[rng.gauss(0, 1) for _ in range(dims)] for _ in range(20)]
    out = []
    for _ in range(n):
        c = rng.choice(centers)
        out.append([x + rng.gauss(0, 0.35) for x in c])
    return out


def recall_at_k(exact_ids: list[object], approx_ids: list[object], k: int) -> float:
    return len(set(exact_ids[:k]) & set(approx_ids[:k])) / k


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", action="store_true", help="use stored enrichment embeddings")
    ap.add_argument("--n", type=int, default=2000, help="synthetic corpus size")
    ap.add_argument("--queries", type=int, default=50)
    ap.add_argument("--oversample", type=int, default=4)
    args = ap.parse_args()

    if args.db:
        from narration_enrichment.db import SessionLocal, list_records_with_embeddings

        db = SessionLocal()
        try:
            rows = list_records_with_embeddings(db)
        finally:
            db.close()
        vectors = [json.loads(r.embedding) for r in rows]
        source = f"DB ({len(vectors)} stored embeddings)"
        if len(vectors) < 50:
            print(f"only {len(vectors)} stored embeddings — too thin to measure recall; "
                  "run without --db for the synthetic bench")
            return 1
    else:
        vectors = synthetic_corpus(args.n, DIMS)
        source = f"synthetic ({args.n} vectors x {DIMS} dims, seeded, 20 clusters)"

    dims = len(vectors[0])
    rng = random.Random(7)
    query_ids = rng.sample(range(len(vectors)), min(args.queries, len(vectors)))

    packed = [pack_binary(v) for v in vectors]
    int8s = [quantize_int8(v) for v in vectors]
    corpus3 = [(i, vectors[i], packed[i]) for i in range(len(vectors))]

    oversamples = [1, 2, 4, 8, 16, 32]
    recalls = {"int8": [], "binary_raw": []}
    two_stage_recalls: dict[int, list[float]] = {o: [] for o in oversamples}
    for qi in query_ids:
        q = vectors[qi]
        exact = sorted(range(len(vectors)), key=lambda i: -cosine_similarity(q, vectors[i]))[:K]
        q8 = quantize_int8(q)
        by_int8 = sorted(range(len(vectors)), key=lambda i: -int8_cosine(q8, int8s[i]))[:K]
        qb = pack_binary(q)
        by_bin = sorted(range(len(vectors)), key=lambda i: -binary_similarity(qb, packed[i], dims))[:K]
        recalls["int8"].append(recall_at_k(exact, by_int8, K))
        recalls["binary_raw"].append(recall_at_k(exact, by_bin, K))
        for o in oversamples:
            two = [key for key, _ in two_stage_top_k(q, corpus3, k=K, oversample=o)]
            two_stage_recalls[o].append(recall_at_k(exact, two, K))

    def avg(xs: list[float]) -> float:
        return sum(xs) / len(xs)

    print(f"corpus: {source} · queries: {len(query_ids)} · k={K}")
    print()
    print(f"{'scheme':<28}{'recall@10':>10}{'bytes/vec':>11}{'vs float32':>12}")
    f32 = memory_bytes(dims, "float32")
    rows_out = [
        ("exact float32 (truth)", 1.0, f32),
        ("int8 cosine", avg(recalls["int8"]), memory_bytes(dims, "int8")),
        ("binary RAW (no rescore)", avg(recalls["binary_raw"]), memory_bytes(dims, "binary")),
    ]
    for name, rec, mem in rows_out:
        print(f"{name:<28}{rec:>10.3f}{mem:>11}{f32 / mem:>11.0f}x")
    print()
    print("2-stage (binary coarse-scan -> oversampled exact rescore) — recall vs the dial:")
    print(f"{'oversample':>12}{'rescored/query':>16}{'recall@10':>11}")
    for o in oversamples:
        print(f"{o:>11}x{K * o:>16}{avg(two_stage_recalls[o]):>11.3f}")
    print()
    print("read it as: int8 ~ free lunch for ranking (scale cancels in cosine).")
    print("The oversample DIAL is the design decision the blogs gloss over: raw binary")
    print("is unusable, and how much rescoring buys recall back is a property of YOUR")
    print("corpus — measure it here before believing a vendor's 95% (rule 3-6).")
    print("wire-in trigger (recorded in quantization.py): ~100k+ vectors, not before.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

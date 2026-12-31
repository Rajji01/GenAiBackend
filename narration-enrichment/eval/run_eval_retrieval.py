"""
Retrieval eval runner — dense vs BM25 vs hybrid on the LIVE enrichment DB
(§3-14 Walk 7). Usage:

    uv run python eval/run_eval_retrieval.py                 # lexical only (FREE — no API call)
    uv run python eval/run_eval_retrieval.py --channels all  # + dense + hybrid (one embed call per case — quota!)
    uv run python eval/run_eval_retrieval.py --rewrite       # walk-51's FLIP-ON GATE: every channel
                                                             # measured twice — raw query vs rewritten
                                                             # query (one extra LLM call per case)

The lexical (BM25) channel costs NOTHING to evaluate — it needs no embedding,
so it runs in CI/anywhere. The dense and hybrid channels need one REAL
embedding call per golden case (rule 3-6: that's live quota, so running them
is Rajat's call — this script is the offline half of P7's "live recall@k"
open leg, and `--channels all` is the live half).

Golden cases name RELEVANT ROWS BY CONTENT (narration substrings), resolved
to row ids at start against the live DB — portable across databases, and a
substring matching zero rows fails LOUDLY (a golden case pointing at absent
data is a dataset bug, not a retriever miss).
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from narration_enrichment import rag  # noqa: E402
from narration_enrichment.db import SessionLocal, list_all_enrichment_records  # noqa: E402
from narration_enrichment.retrieval_eval import compare_retrievers  # noqa: E402
from narration_enrichment.service import get_raw_client  # noqa: E402

GOLDEN = Path(__file__).parent / "golden_retrieval.json"
K = 3  # matches rag.TOP_K — judge the retriever at the depth the prompt actually uses


def resolve_relevant_ids(db, cases: list[dict]) -> list[dict]:
    rows = list_all_enrichment_records(db)
    resolved = []
    for case in cases:
        ids = {
            r.id
            for r in rows
            if any(sub.lower() in r.narration.lower() for sub in case["relevant_narration_contains"])
        }
        if not ids:
            raise SystemExit(
                f"golden case {case['id']!r}: no DB row matches "
                f"{case['relevant_narration_contains']} — seed the data or fix the case"
            )
        resolved.append({"id": case["id"], "query": case["query"], "relevant": ids})
    return resolved


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--channels",
        default="bm25",
        help="'bm25' (free, default) or 'all' (adds dense + hybrid — one live embed call per case)",
    )
    parser.add_argument(
        "--mmr",
        action="store_true",
        help=("walk-137's eval gate: adds a hybrid_mmr row (requires --channels all) "
              "measuring the SAME production path with RETRIEVAL_MMR toggled on. "
              "Flip the flag only if this row wins — diversity LOWERS relevance on "
              "already-clean pools (the 2026 finding), so it must earn itself here."),
    )
    parser.add_argument(
        "--rewrite",
        action="store_true",
        help=("walk-51's eval gate, runnable: measure every channel on the RAW query and on "
              "the REWRITTEN query side by side (one live LLM rewrite call per case — quota). "
              "Flip CHAT_QUERY_REWRITE on only if the *_rw rows win here, on YOUR corpus."),
    )
    parser.add_argument(
        "--rerank",
        action="store_true",
        help=("walk-200's eval gate: adds a hybrid_rr row (requires --channels all) "
              "measuring the SAME production path with RETRIEVAL_RERANK toggled on — "
              "one extra LLM call per case. Flip the flag only if this row wins AND "
              "the extra round-trip latency is affordable on the target path."),
    )
    args = parser.parse_args()

    db = SessionLocal()
    try:
        golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
        cases = resolve_relevant_ids(db, golden["cases"])

        def bm25_retrieve(query: str) -> list[int]:
            # query_embedding=None IS the lexical-only path (the embed-outage
            # degrade) — reusing the production code path, not a test double.
            return [r.id for r in rag.hybrid_find_similar_examples(db, query, None, top_k=K)]

        retrievers = {"bm25": bm25_retrieve}

        if args.channels == "all":
            raw_client = get_raw_client()
            embeddings: dict[str, list[float]] = {}

            def _embed_once(query: str) -> list[float]:
                # ONE live embed per unique query, shared by dense AND hybrid —
                # same one-embedding-two-searches economy as the request path.
                if query not in embeddings:
                    embeddings[query] = rag.embed_text(raw_client, query, task_type="RETRIEVAL_QUERY")
                return embeddings[query]

            retrievers["dense"] = lambda q: [
                r.id for r in rag.find_similar_examples(db, _embed_once(q), top_k=K)
            ]
            retrievers["hybrid"] = lambda q: [
                r.id for r in rag.hybrid_find_similar_examples(db, q, _embed_once(q), top_k=K)
            ]

            if args.mmr:
                # Toggle the real setting around the real call — the gate
                # measures the production lever, not a reimplementation
                # (the walk-63 rule). No extra quota: MMR is pure math
                # over the embed the hybrid row already paid for.
                def hybrid_mmr(q: str) -> list[int]:
                    rag._settings.retrieval_mmr = True
                    try:
                        return [
                            r.id for r in rag.hybrid_find_similar_examples(
                                db, q, _embed_once(q), top_k=K
                            )
                        ]
                    finally:
                        rag._settings.retrieval_mmr = False

                retrievers["hybrid_mmr"] = hybrid_mmr

            if args.rerank:
                # Walk 200's gate: toggle the real flag around the real call
                # (walk-63 rule). COSTS one extra LLM call per golden case on
                # top of the embed — and remember the flip decision weighs
                # LATENCY too: this adds a full LLM round-trip per retrieval
                # in prod, which recall@k does not show.
                def hybrid_rr(q: str) -> list[int]:
                    rag._settings.retrieval_rerank = True
                    try:
                        return [
                            r.id for r in rag.hybrid_find_similar_examples(
                                db, q, _embed_once(q), top_k=K
                            )
                        ]
                    finally:
                        rag._settings.retrieval_rerank = False

                retrievers["hybrid_rr"] = hybrid_rr
        elif args.mmr:
            print("(--mmr needs --channels all: MMR requires a live query embedding)")
        elif args.rerank:
            print("(--rerank needs --channels all: it reorders the hybrid channel)")

        if args.rewrite:
            # The walk-51 contract, reproduced exactly: the REWRITE feeds the
            # search; a failed rewrite degrades to the original text (so a
            # dead provider turns the *_rw rows into copies of the raw rows
            # instead of killing the run). Uses the SAME production function
            # the chat path uses — the gate measures the real lever.
            from narration_enrichment.chat_service import _rewrite_query  # noqa: E402

            rewritten: dict[str, str] = {}

            def _rw(query: str) -> str:
                if query not in rewritten:
                    rewritten[query] = _rewrite_query(query) or query
                return rewritten[query]

            for name in list(retrievers):
                base = retrievers[name]
                retrievers[name + "_rw"] = (lambda b: lambda q: b(_rw(q)))(base)

        table = compare_retrievers(cases, retrievers, k=K)
    finally:
        db.close()

    print(f"\nretrieval eval @ k={K} over {len(cases)} golden cases\n")
    print(f"{'channel':10} {'recall@k':>9} {'MRR':>7}")
    for name, row in table.items():
        print(f"{name:10} {row['recall_at_k']:>9.3f} {row['mrr']:>7.3f}")
    print("\nper-case (the number that moved is a QUERY, not an average):")
    for name, row in table.items():
        for c in row["per_case"]:
            print(f"  [{name}] {c['id']:28} recall={c['recall_at_k']:.2f} rr={c['reciprocal_rank']:.2f}")
    if "dense" not in table:
        print("\n(dense + hybrid skipped — free lexical-only run; add --channels all to spend quota)")
    if "hybrid_mmr" in table:
        print("\nmmr gate: compare hybrid vs hybrid_mmr — flip RETRIEVAL_MMR=true only "
              "if the mmr row WINS; on a clean pool, expect it to lose (that is the point).")
    if "hybrid_rr" in table:
        print("\nrerank gate: compare hybrid vs hybrid_rr — flip RETRIEVAL_RERANK=true only "
              "if the rr row WINS here AND the path can afford one extra LLM round-trip "
              "per retrieval (recall@k cannot see the latency price).")
    if any(name.endswith("_rw") for name in table):
        print("\nrewrite gate: compare each channel vs its *_rw twin — flip "
              "CHAT_QUERY_REWRITE=true only if the rewritten rows WIN on this corpus.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

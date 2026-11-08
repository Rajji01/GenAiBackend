"""
Retrieval evaluation — recall@k + MRR over a golden set (§3-14 Walk 7).

The question every RAG system must answer with a NUMBER, not a vibe:
"is my retriever actually finding the right documents?" — and its sequel,
"did hybrid (P7) really beat dense-only, and by how much?" Generation quality
is capped by retrieval quality: if the right chunk never enters the prompt,
no amount of prompt engineering can cite it (the earned-citations rule makes
that structural). So retrieval gets ITS OWN eval, upstream of the LLM-judged
one — and it is fully CODE-GRADED: rank arithmetic, no model in the loop,
deterministic, free, runs in CI.

Metrics (the standard pair, BEIR/RAGAS-style):
- recall@k   — "of the known-relevant items, what fraction showed up in the
               top k?" The retriever's job in one number. Per-case, then
               averaged (macro-average: every query counts equally, so one
               easy query with many relevant items can't paper over a hard
               one with a single needle).
- MRR        — mean reciprocal rank of the FIRST relevant hit (1/rank; 0 if
               absent). Position-sensitive where recall@k is not: rank 1 and
               rank k count the same for recall, but the prompt-weave puts
               higher ranks first, so being #1 genuinely matters.

Shape: this module is PURE — metrics + a harness over an injected
`retrieve(query) -> ordered ids` callable. It does not import rag.py or the
DB; the comparison script (eval/run_eval_retrieval.py) binds it to the real
channels (dense / BM25 / hybrid), and the tests bind it to hand-built
retrievers. Same seam discipline as eval/run_eval.py vs record_eval_run.

Honest limits (rule 3-6): recall@k needs LABELED relevance (the golden set
is human truth, small by construction — it measures the retriever on YOUR
queries, not universal quality); macro-averages over ~10 cases move in big
steps (one case = ±10 points), so trends across runs matter more than any
single number.
"""

from collections.abc import Callable, Iterable, Sequence
from typing import Any


def recall_at_k(relevant: Iterable[Any], retrieved: Sequence[Any], k: int) -> float:
    """Fraction of the relevant items present in the top-k retrieved.

    `relevant` must be non-empty — a golden case with no relevant ids is a
    dataset bug worth failing loudly on (an empty set would make every
    retriever score perfectly on it, silently inflating the average).
    """
    relevant_set = set(relevant)
    if not relevant_set:
        raise ValueError("recall_at_k: empty relevant set — golden-case bug")
    if k < 1:
        raise ValueError(f"recall_at_k: k must be >= 1, got {k}")
    top_k = set(retrieved[:k])
    return len(relevant_set & top_k) / len(relevant_set)


def reciprocal_rank(relevant: Iterable[Any], retrieved: Sequence[Any]) -> float:
    """1 / rank of the FIRST relevant item (1-indexed); 0.0 if none made it.
    Duplicates in `retrieved` are counted at their first position — a
    retriever that pads with repeats earns nothing extra for it."""
    relevant_set = set(relevant)
    if not relevant_set:
        raise ValueError("reciprocal_rank: empty relevant set — golden-case bug")
    for rank, item in enumerate(retrieved, start=1):
        if item in relevant_set:
            return 1.0 / rank
    return 0.0


def evaluate_retriever(
    cases: Sequence[dict],
    retrieve: Callable[[str], Sequence[Any]],
    *,
    k: int = 5,
) -> dict:
    """Run one retriever over the golden set; macro-averaged recall@k + MRR.

    Each case: {"id": str, "query": str, "relevant": [ids...]}. `retrieve`
    returns ids best-first; the harness truncates to k for recall (MRR reads
    the full returned list — a hit at rank k+1 still earns its 1/(k+1),
    which keeps MRR useful for diagnosing "right doc, ranked too low").
    Per-case rows are kept so a regression is traceable to the exact query
    that moved, not just a shifted average (the eval-history lesson, P3 D5).
    """
    if not cases:
        raise ValueError("evaluate_retriever: empty golden set")
    per_case: list[dict] = []
    for case in cases:
        retrieved = list(retrieve(case["query"]))
        per_case.append(
            {
                "id": case.get("id", case["query"][:40]),
                "recall_at_k": recall_at_k(case["relevant"], retrieved, k),
                "reciprocal_rank": reciprocal_rank(case["relevant"], retrieved),
                "retrieved_top_k": retrieved[:k],
            }
        )
    n = len(per_case)
    return {
        "k": k,
        "cases": n,
        "recall_at_k": sum(c["recall_at_k"] for c in per_case) / n,
        "mrr": sum(c["reciprocal_rank"] for c in per_case) / n,
        "per_case": per_case,
    }


def compare_retrievers(
    cases: Sequence[dict],
    retrievers: dict[str, Callable[[str], Sequence[Any]]],
    *,
    k: int = 5,
) -> dict[str, dict]:
    """The P7 question as a table: {"dense": {...}, "bm25": {...},
    "hybrid": {...}} — same golden set, same k, one row per channel. The
    caller reads the rows side by side; this function deliberately does NOT
    declare a winner (a 2-point recall gap on 10 cases is one query — the
    honest read is the per_case diff, not a crowned champion)."""
    return {
        name: evaluate_retriever(cases, retrieve, k=k)
        for name, retrieve in retrievers.items()
    }

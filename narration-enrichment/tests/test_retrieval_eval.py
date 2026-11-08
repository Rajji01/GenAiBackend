"""
Retrieval eval harness (Walk 7) — recall@k + MRR, code-graded, no model.

Pins: the metric arithmetic (including the edge cases a plausible-looking
implementation gets wrong), the loud failures on golden-set bugs, the
macro-average, MRR reading past k, and the dense-vs-lexical comparison shape
with the P7 exact-token scenario reproduced on hand-built retrievers.

No network, no DB — the module is pure by design (the runner binds it to the
real channels; these tests bind it to known-answer fakes).
"""

import pytest

from narration_enrichment.retrieval_eval import (
    compare_retrievers,
    evaluate_retriever,
    recall_at_k,
    reciprocal_rank,
)

# --- recall@k -----------------------------------------------------------------


def test_recall_full_partial_zero():
    assert recall_at_k({1, 2}, [1, 2, 9], k=3) == 1.0
    assert recall_at_k({1, 2}, [1, 8, 9], k=3) == 0.5
    assert recall_at_k({1, 2}, [7, 8, 9], k=3) == 0.0


def test_recall_respects_k_cutoff():
    # the relevant item exists in the list but BELOW the cutoff — recall@2
    # must not credit it (that's the whole point of "@k").
    assert recall_at_k({5}, [1, 2, 5], k=2) == 0.0
    assert recall_at_k({5}, [1, 2, 5], k=3) == 1.0


def test_recall_duplicate_retrieved_ids_do_not_double_count():
    # a retriever padding with repeats earns nothing: 1 of 2 relevant found.
    assert recall_at_k({1, 2}, [1, 1, 1], k=3) == 0.5


def test_golden_case_bugs_fail_loudly():
    with pytest.raises(ValueError):
        recall_at_k(set(), [1, 2], k=3)  # empty relevant = dataset bug
    with pytest.raises(ValueError):
        recall_at_k({1}, [1], k=0)  # nonsense k
    with pytest.raises(ValueError):
        reciprocal_rank([], [1, 2])


# --- MRR ------------------------------------------------------------------------


def test_reciprocal_rank_positions():
    assert reciprocal_rank({1}, [1, 8, 9]) == 1.0
    assert reciprocal_rank({9}, [1, 8, 9]) == pytest.approx(1 / 3)
    assert reciprocal_rank({5}, [1, 8, 9]) == 0.0


# --- evaluate_retriever ---------------------------------------------------------


_CASES = [
    {"id": "a", "query": "qa", "relevant": [1]},
    {"id": "b", "query": "qb", "relevant": [2]},
]


def test_macro_average_and_per_case_rows():
    # retriever nails case a at rank 1, misses case b entirely.
    fake = {"qa": [1, 7], "qb": [8, 9]}
    report = evaluate_retriever(_CASES, lambda q: fake[q], k=2)
    assert report["cases"] == 2
    assert report["recall_at_k"] == 0.5  # (1.0 + 0.0) / 2 — each query counts equally
    assert report["mrr"] == 0.5
    assert [c["id"] for c in report["per_case"]] == ["a", "b"]
    assert report["per_case"][0]["retrieved_top_k"] == [1, 7]


def test_mrr_reads_past_k_recall_does_not():
    # hit at rank 3 with k=2: recall@2 = 0 (didn't make the prompt), but MRR
    # still records 1/3 — "right doc, ranked too low" stays diagnosable.
    report = evaluate_retriever(
        [{"id": "a", "query": "q", "relevant": [5]}], lambda q: [1, 2, 5], k=2
    )
    assert report["recall_at_k"] == 0.0
    assert report["mrr"] == pytest.approx(1 / 3)


def test_empty_golden_set_fails_loudly():
    with pytest.raises(ValueError):
        evaluate_retriever([], lambda q: [], k=3)


# --- compare_retrievers: the P7 exact-token scenario, in numbers ---------------


def test_dense_vs_lexical_comparison_table():
    # Corpus truth: row 1 carries the exact UPI ref token; row 2 is the
    # semantic food-delivery match. The DENSE fake blurs digit runs (misses
    # case 1, wins case 2); the LEXICAL fake matches tokens (wins case 1,
    # misses case 2) — the P7 thesis reproduced on known answers.
    cases = [
        {"id": "exact-token", "query": "UPI/509912345678", "relevant": [1]},
        {"id": "semantic", "query": "ordered dinner online", "relevant": [2]},
    ]
    dense = {"UPI/509912345678": [9, 2], "ordered dinner online": [2, 9]}
    lexical = {"UPI/509912345678": [1, 9], "ordered dinner online": [9, 8]}
    # hybrid fake = RRF-ish union keeping each channel's winner on top.
    hybrid = {"UPI/509912345678": [1, 2], "ordered dinner online": [2, 1]}

    table = compare_retrievers(
        cases,
        {
            "dense": lambda q: dense[q],
            "bm25": lambda q: lexical[q],
            "hybrid": lambda q: hybrid[q],
        },
        k=2,
    )
    assert table["dense"]["recall_at_k"] == 0.5   # semantic only
    assert table["bm25"]["recall_at_k"] == 0.5    # exact-token only
    assert table["hybrid"]["recall_at_k"] == 1.0  # fusion covers both blind spots
    # and the table names WHICH case each channel lost:
    dense_by_case = {c["id"]: c["recall_at_k"] for c in table["dense"]["per_case"]}
    assert dense_by_case == {"exact-token": 0.0, "semantic": 1.0}

"""
Lesson 24 — Multi-index Retriever + Reciprocal Rank Fusion — ZERO-QUOTA.
Explainer: 24_retriever_rrf.md. Notebook ref: ../005_hybrid.ipynb.

Teen cheezein, sab asserted:
  1. Course ka RRF worked example (k=1: 0.833/0.75/0.583) — hand-math
     AUR tere production `rrf_fuse` dono se, exact same numbers.
  2. Course ka Retriever (005_hybrid.ipynb se faithful: id(doc) dedup,
     k*5 overfetch, 1-based ranks, absent=inf=no contribution) report.md
     pe: REAL BM25 (L23) + recorded dense channel -> fusion finance-
     intruder ko top-2 se bahar karta hai.
  3. Notebook ka chhipa coupling: dedup id(doc) pe hai, content pe
     nahi — alag dict-copies do to wahi section KABHI merge nahi hota.
     (Self-caught: is file ka PEHLA draft L23 ki dict()-copy karne wali
     BM25Index use karta tha — fusion chupchap kabhi merge nahi hua,
     har entry single-channel thi. Wahi trap, mere apne code me.)

Run (no key, no network):
    python anthropic-course/concepts/24_retriever_rrf.py
"""

import importlib.util
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[2] / "narration-enrichment" / "src"))
from narration_enrichment.bm25 import BM25 as ProjectBM25, rrf_fuse  # noqa: E402

INF = float("inf")


class BM25RefIndex:
    """BM25 channel jo doc REFERENCES store karta hai — course ka
    notebook bhi yahi karta hai (`self.documents.append(document)`,
    no copy), kyunki id(doc)-fusion ISI pe tika hai. L23 ki BM25Index
    defensive `dict()`-copy karti thi — retriever ke saath wo copy hi
    silent no-merge bug ban gayi (upar docstring). Scoring = tera
    production bm25.py."""

    def __init__(self):
        self._docs = []

    def add_document(self, document):
        self._docs.append(document)  # REFERENCE — id() ka contract

    def search(self, query, k=1):
        scores = ProjectBM25([d["content"] for d in self._docs]).scores(query)
        ranked = sorted(zip(self._docs, scores), key=lambda ds: ds[1], reverse=True)
        return [(d, s) for d, s in ranked if s > 0][:k]


class Retriever:
    """005_hybrid.ipynb ka Retriever, compact-faithful: same dedup
    (id(doc)!), same k*5 candidate over-fetch, same 1-based ranks with
    absent = inf = contributes nothing (no penalty — repo ke rrf_fuse
    ka bhi yahi semantic)."""

    def __init__(self, *indexes):
        if not indexes:
            raise ValueError("At least one index must be provided")
        self._indexes = list(indexes)

    def add_document(self, document):
        # EK HI dict object dono indexes me jaata hai — id()-dedup ISI
        # pe depend karta hai (demo 3 me todte hain).
        for index in self._indexes:
            index.add_document(document)

    def search(self, query_text, k=1, k_rrf=60):
        all_results = [ix.search(query_text, k=k * 5) for ix in self._indexes]
        doc_ranks = {}
        for i, results in enumerate(all_results):
            for rank, (doc, _) in enumerate(results):
                entry = doc_ranks.setdefault(
                    id(doc), {"doc": doc, "ranks": [INF] * len(self._indexes)})
                entry["ranks"][i] = rank + 1
        scored = [(e["doc"], sum(1.0 / (k_rrf + r) for r in e["ranks"] if r != INF))
                  for e in doc_ranks.values()]
        scored = [(d, s) for d, s in scored if s > 0]
        scored.sort(key=lambda ds: ds[1], reverse=True)
        return scored[:k]


class RecordedIndex:
    """Dense channel ka playback (quota-free): fixed ranking lautata
    hai — course module ke vector-only result ka stand-in. SAME doc
    objects, warna id()-fusion kabhi match na kare."""

    def __init__(self):
        self._docs, self._order = [], []

    def add_document(self, document):
        self._docs.append(document)

    def set_ranking(self, doc_indices):
        self._order = list(doc_indices)

    def search(self, query, k=1):
        return [(self._docs[i], 0.0) for i in self._order[:k]]


if __name__ == "__main__":
    # ---- 1) Course ka worked example, k_rrf=1 ------------------------
    # Vector: S2(1) S7(2) S6(3) · BM25: S6(1) S2(2) S7(3)
    hand = {
        "S2": 1 / (1 + 1) + 1 / (1 + 2),   # 0.8333 — dono me achha
        "S7": 1 / (1 + 2) + 1 / (1 + 3),   # 0.5833
        "S6": 1 / (1 + 3) + 1 / (1 + 1),   # 0.75
    }
    assert abs(hand["S2"] - 0.833) < 1e-3 and abs(hand["S6"] - 0.75) < 1e-9
    assert abs(hand["S7"] - 0.583) < 1e-3
    # Tera production rrf_fuse (0-based enumerate, 1/(k+rank+1)) — SAME math:
    fused = rrf_fuse([["S2", "S7", "S6"], ["S6", "S2", "S7"]], k=1)
    for key in hand:
        assert abs(fused[key] - hand[key]) < 1e-12, (key, fused[key], hand[key])
    assert sorted(fused, key=fused.get, reverse=True) == ["S2", "S6", "S7"]
    print("worked example: S2=0.833 > S6=0.750 > S7=0.583 — hand == rrf_fuse (exact)")
    # k_rrf ka matlab: rank1-vs-rank2 gap k=1 pe 0.167, k=60 pe 0.00026 —
    # 60 head ko FLATTEN karta hai (course ne clarity ke liye 1 liya).
    gap1, gap60 = 1 / 2 - 1 / 3, 1 / 61 - 1 / 62
    assert gap1 / gap60 > 600
    print(f"k_rrf flattening: rank1-rank2 gap {gap1:.3f} (k=1) vs {gap60:.5f} (k=60)")

    # ---- 2) report.md: real BM25 + recorded dense -> hybrid ----------
    text = (HERE.parents[1] / "report.md").read_text(encoding="utf-8")
    chunks = re.split(r"\n## ", text)
    sec = {n: next(i for i, c in enumerate(chunks)
                   if c.startswith(f"Section {n}:")) for n in (2, 3, 7, 10)}

    bm25, dense = BM25RefIndex(), RecordedIndex()
    retriever = Retriever(bm25, dense)
    docs = [{"content": c} for c in chunks]
    for d in docs:
        retriever.add_document(d)
    # Course ke vector-only result ka playback: cybersecurity pehle,
    # FINANCE doosra (the intruder), software bhi list me (course ke
    # hybrid output S10>S2 ke liye zaroori — RRF me jo DONO list me
    # hai wahi upar aata hai; ek channel se absent = no contribution).
    dense.set_ranking([sec[10], sec[3], sec[2]])

    results = retriever.search("What happened with INC-2023-Q4-011?", k=3)
    heads = [doc["content"].split("\n")[0][:50] for doc, _ in results]
    print("\nhybrid top-3:")
    for h, (_, s) in zip(heads, results):
        print(f"  {s:.5f}  {h}")
    top2 = " | ".join(heads[:2])
    assert "Cybersecurity" in top2 and "Software Engineering" in top2, heads
    assert all("Financial" not in h for h in heads[:2]), heads
    # THE MERGE PROOF: S10 = dense-1 + bm25-2 = 1/61 + 1/62; S2 =
    # bm25-1 + dense-3 = 1/61 + 1/63 — DONO entries do-channel sums
    # (pehle draft me copy-bug se har entry single-channel thi). Course
    # ka hybrid result reproduced: S10 > S2, finance top-2 se bahar.
    assert "Cybersecurity" in heads[0] and "Software Engineering" in heads[1]
    assert abs(results[0][1] - (1 / 61 + 1 / 62)) < 1e-12, results[0][1]
    assert abs(results[1][1] - (1 / 61 + 1 / 63)) < 1e-12, results[1][1]
    print("fusion fixed it: S10 = 1/61+1/62 > S2 = 1/61+1/63 (dono MERGED sums);"
          " finance-intruder bahar")

    # ---- 3) id(doc) coupling — the notebook's hidden contract --------
    a, b = BM25RefIndex(), RecordedIndex()
    bad = Retriever(a, b)
    x1, x2 = {"content": "incident INC-2023-Q4-011 report"}, \
             {"content": "incident INC-2023-Q4-011 report"}  # equal, not identical
    a.add_document(x1)
    a.add_document({"content": "unrelated filler about materials"})
    b.add_document(x2)
    b.set_ranking([0])
    res = bad.search("INC-2023-Q4-011", k=5)
    dupes = [doc for doc, _ in res if "INC-2023" in doc["content"]]
    assert len(dupes) == 2, "copies NEVER merge — id() identity, not content"
    print("\ntrap pinned: same content via separate dicts = 2 un-merged entries "
          "(id(doc) dedup); prod me STABLE id (row id/checksum) use hota hai — rrf_fuse keys")

    print("\nALL ASSERTS GREEN — fusion by RANKS; identity by STABLE KEYS, not object ids.")

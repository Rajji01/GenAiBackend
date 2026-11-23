"""
Lesson 22 — RAG implementation: the VectorIndex — ZERO-QUOTA runnable.
Explainer: 22_vector_index.md. Live twin: 22_vector_index_live.py.

Course ka helper-class (VectorIndex: add_vector + search -> (doc,
distance) pairs) yahan se REIMPLEMENT + assert hota hai — L21 ka
"list + sort" ab ek naam-wali class hai, jo conceptually wahi hai jo
tera rag.py SQLite rows pe karta hai.

Run (no key, no network):
    python anthropic-course/concepts/22_vector_index.py
"""

import math


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


class VectorIndex:
    """Course ke VectorIndex ka minimal core.

    Do design-decisions jo course highlight karta hai:
    - embedding ke SAATH original document store hota hai — embeddings
      one-way hain (numbers se text wapas nahi aata); search ko TEXT
      lautana hai, isliye content (ya uska pointer) row me hi rehta hai.
    - search DISTANCE lautata hai (1 - cosine similarity), ascending:
      chhota = zyada similar. Vector-DB docs isi vocabulary me hote hain.
    """

    def __init__(self):
        self._rows = []  # (embedding, document) pairs

    def add_vector(self, embedding, document):
        self._rows.append((list(embedding), dict(document)))

    def search(self, query_embedding, k=1):
        scored = [(doc, 1.0 - cosine(query_embedding, emb))
                  for emb, doc in self._rows]
        scored.sort(key=lambda dd: dd[1])
        return scored[:k]


if __name__ == "__main__":
    # L21 ke toy vectors — ab class ke through (RAW, unnormalized: see assert 4).
    medical_raw, software_raw = [0.97, 0.34], [0.30, 0.97]
    query = [0.1, 0.89]

    store = VectorIndex()
    store.add_vector(medical_raw, {"content": "XDR-47, a 'bug' we have not seen"})
    store.add_vector(software_raw, {"content": "infection vectors in our distributed systems"})

    # 1) search -> (doc, distance), ascending; metadata round-trips (TEXT
    #    wapas milta hai, numbers nahi — "why store the original text").
    results = store.search(query, 2)
    (doc1, d1), (doc2, d2) = results
    assert "infection vectors" in doc1["content"], "software section must win"
    assert d1 < d2, "ascending distance = most similar first"
    assert abs(d1 - (1 - 0.982)) < 2e-3 and abs(d2 - (1 - 0.434)) < 2e-3
    print(f"top-2: {d1:.3f} {doc1['content'][:40]!r}  |  {d2:.3f} {doc2['content'][:30]!r}")

    # 2) k ke contracts: k=1 trims, k > rows caps at rows, empty store = [].
    assert len(store.search(query, 1)) == 1
    assert len(store.search(query, 50)) == 2
    assert VectorIndex().search(query, 3) == []
    print("k-contracts hold: trims at k, caps at corpus size, empty store -> []")

    # 3) Distance vocabulary: course ke "0.71 = closest" ka matlab
    #    similarity 0.29 tha — WINNER phir bhi. Absolute score ka koi
    #    universal matlab nahi (model-specific scale); RANKING matter
    #    karti hai. Threshold (jaise tera cache ka 0.985) model ke saath
    #    CALIBRATE hota hai, copy nahi (S10 ka re-validate beat).
    assert abs((1 - 0.71) - 0.29) < 1e-9
    print("distance 0.71 == similarity 0.29 — winner by RANK, not by absolute score")

    # 4) Cosine MAGNITUDE-invariant hai: normalized vectors add karo ya
    #    raw — ranking AUR distances dono identical (normalization ka
    #    asli customer dot-product-shortcut hai, cosine nahi — L20/21).
    def normalize(v):
        n = math.sqrt(sum(x * x for x in v))
        return [x / n for x in v]

    store_norm = VectorIndex()
    store_norm.add_vector(normalize(medical_raw), {"content": "med"})
    store_norm.add_vector(normalize(software_raw), {"content": "soft"})
    for (_, da), (_, db) in zip(store.search(query, 2), store_norm.search(query, 2)):
        assert abs(da - db) < 1e-12
    print("raw vs normalized rows: identical distances (cosine ignores magnitude)")

    print("\nALL ASSERTS GREEN — the 'vector database' is ~20 lines; scale is what you buy later.")

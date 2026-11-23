"""
Lesson 23 — BM25 lexical search — ZERO-QUOTA runnable (poora lesson free:
lexical channel ko API chahiye hi nahi — yehi uska pehla production gun).
Explainer: 23_bm25.md.

Course ka BM25Index (VectorIndex ka interface-twin: add_document +
search) yahan minimal implement hota hai, report.md pe course ka exact
INC-2023-Q4-011 case chalta hai, aur phir TERE P7 `bm25.py` se ranking
CROSS-CHECK hoti hai — lesson aur production ek hi jawab dein, assert ke
saath.

Run (no key, no network):
    python anthropic-course/concepts/23_bm25.py
"""

import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[2] / "narration-enrichment" / "src"))
from narration_enrichment.bm25 import BM25 as ProjectBM25  # noqa: E402

# Tokenizer = RETRIEVAL DECISION, formula ka footnote nahi:
# course "INC-2023-Q4-011" ko EK token rakhta hai (whitespace split);
# tera repo alnum-split karta hai -> ["inc","2023","q4","011"] — kyunki
# bank narrations `UPI/NETFLIX/Payment` jaise hote hain, wahan non-alnum
# pe todna hi domain-right hai. Dono me ID ke hisse RARE rehte hain, to
# dono jeet-te hain — par partial-ID query ("INC-2023 wala kya tha?")
# sirf split-tokenizer pakdega; exact-phrase guarantee sirf whole-token.
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text):
    return _TOKEN_RE.findall(text.lower())


class BM25Index:
    """Course-interface twin of L22's VectorIndex — same contract,
    different engine. NOTE: search SCORE lautata hai (unbounded,
    bada = behtar), cosine-DISTANCE nahi — scales incomparable hain,
    aur yehi incomparability agla lesson (merging) RRF se solve karta
    hai, score-mixing se nahi."""

    K1, B = 1.5, 0.75  # literature defaults; bina eval ke tuning = §3-7 bait

    def __init__(self):
        self._docs, self._tokens = [], []

    def add_document(self, document):
        self._docs.append(dict(document))
        self._tokens.append(tokenize(document["content"]))

    def _idf(self, term, n, df):
        d = df.get(term, 0)
        if d == 0:
            return 0.0
        # Classic BM25 idf NEGATIVE ho sakta hai (aadhi-se-zyada corpus
        # me baitha term) — common-term MATCH ko no-match se bura bana
        # deta, retrieval nonsense. Ye "+1" variant hamesha >0 rakhta
        # hai (har-doc-wala term ~0.1 — practically zero weight), aur
        # max(0,...) floor belt-and-braces hai.
        return max(0.0, math.log((n - d + 0.5) / (d + 0.5) + 1.0))

    def search(self, query, k=1):
        n = len(self._docs)
        avgdl = sum(len(t) for t in self._tokens) / n
        df = {}
        for toks in self._tokens:
            for t in set(toks):
                df[t] = df.get(t, 0) + 1
        q = tokenize(query)
        scored = []
        for doc, toks in zip(self._docs, self._tokens):
            tf = {}
            for t in toks:
                tf[t] = tf.get(t, 0) + 1
            norm = self.K1 * (1 - self.B + self.B * len(toks) / avgdl)
            s = sum(self._idf(t, n, df) * tf[t] * (self.K1 + 1) / (tf[t] + norm)
                    for t in q if t in tf)
            scored.append((doc, s))
        scored.sort(key=lambda ds: ds[1], reverse=True)  # DESC — score, not distance
        return scored[:k]


if __name__ == "__main__":
    text = (HERE.parents[1] / "report.md").read_text(encoding="utf-8")
    chunks = re.split(r"\n## ", text)

    store = BM25Index()
    for chunk in chunks:
        store.add_document({"content": chunk})

    # 1) Course ka case: exact incident-ID query. Dense search yahan
    #    "semantically related" finance section ghusa deta tha; BM25 ke
    #    top-2 EXACTLY wahi do sections jo ID carry karte hain.
    results = store.search("What happened with INC-2023-Q4-011?", 3)
    top2 = [doc["content"].split("\n")[0][:60] for doc, _ in results[:2]]
    print("top-2:", " | ".join(top2))
    assert any("Software Engineering" in t for t in top2), top2
    assert any("Cybersecurity" in t for t in top2), top2
    assert all("INC-2023-Q4-011" in doc["content"] for doc, _ in results[:2])
    print("both top hits actually CONTAIN the ID — lexical ka core promise")

    # 2) Rarity weighting (step 3 of the course): 'the' 14/15 docs me =>
    #    idf ~0.1 (practically zero); ID ka token 2 docs me => ~19x
    #    zyada. Common word query me ho to contribution negligible.
    n = len(chunks)
    df = {}
    for c in chunks:
        for t in set(tokenize(c)):
            df[t] = df.get(t, 0) + 1
    idx = BM25Index()
    idf_the, idf_id = idx._idf("the", n, df), idx._idf("011", n, df)
    assert idf_the < 0.15 and idf_id > 1.0 and idf_id > 15 * idf_the
    print(f"idf('the')={idf_the:.3f}  idf('011')={idf_id:.2f} — rarity IS the weight")

    # 3) TF saturation (k1): 10 mentions != 10x score — keyword-stuffing
    #    linear me nahi badalta.
    sat = ProjectBM25(["x " + "incident " * 1 + "pad " * 20,
                       "x " + "incident " * 10 + "pad " * 11])
    s1, s10 = sat.scores("incident")
    assert s10 < 10 * s1 and s10 > s1
    print(f"tf=1 -> {s1:.2f}, tf=10 -> {s10:.2f} (saturates, not linear)")

    # 4) Length normalization (b): same tf, lamba doc HAARTA hai — lambai
    #    se jeetna free nahi.
    ln = ProjectBM25(["incident report " + "pad " * 5,
                      "incident report " + "pad " * 200])
    short, long_ = ln.scores("incident")
    assert short > long_
    print(f"short doc {short:.2f} > long doc {long_:.2f} (length-normalized)")

    # 5) CROSS-CHECK: lesson ki BM25Index vs tera production bm25.py —
    #    same corpus, same query, SAME top-2 set + same winner.
    prod = ProjectBM25(chunks)
    prod_scores = prod.scores("What happened with INC-2023-Q4-011?")
    prod_rank = sorted(range(n), key=lambda i: prod_scores[i], reverse=True)
    mine_rank = [chunks.index(doc["content"]) for doc, _ in results]
    assert prod_rank[0] == mine_rank[0]
    assert set(prod_rank[:2]) == set(mine_rank[:2])
    print("lesson BM25Index == production bm25.py on top-2 (cross-checked)")

    print("\nALL ASSERTS GREEN — aur poora lesson 0 API calls me chala: "
          "the lexical channel evals for FREE.")

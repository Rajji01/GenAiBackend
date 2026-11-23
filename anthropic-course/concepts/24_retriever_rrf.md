# Lesson 24 — Multi-index Retriever + RRF (hybrid search, joda hua)

> **Course module:** the multi-index pipeline (Retriever + reciprocal rank fusion).
> **Notebook ref:** [`005_hybrid.ipynb`](../005_hybrid.ipynb) (Rajat-downloaded — is
> baar implementation details notebook se hi mile, aur teen catches bhi §4).
> **Runnable:** [`24_retriever_rrf.py`](24_retriever_rrf.py) — ZERO quota, ALL GREEN:
> course ka worked example hand-math + **production `rrf_fuse` se exact-match**, real
> BM25 + recorded-dense fusion report.md pe (S10 > S2, finance-intruder bahar, dono
> scores two-channel MERGED sums), aur id(doc)-trap asserted.

---

## 1. RRF — scores phenko, RANKS jodo

Do channels, do incomparable scales (L23 §4: cosine-distance bounded, BM25 unbounded).
Fusion ka galat jawab weighted score-mixing (per-corpus calibration jo drift karti hai);
sahi jawab: har channel ki RANKING lo aur jodo —

`RRF(d) = Σ 1/(k + rank_i(d))` — course ka k=1 example asserted: S2 = ½+⅓ = **0.833**
> S6 = ¼+½ = **0.75** > S7 = ⅓+¼ = 0.583. Intuition jo course bolta hai: S2 dono me
achha tha, isliye upar — **"appearing high in BOTH beats topping ONE"** (tere
`rrf_fuse` ka docstring, word-for-word yahi).

- **k_rrf = head-flattener:** rank1-vs-rank2 gap k=1 pe 0.167, k=60 pe 0.00026 (~600×
  chhota). Course ne clarity ke liye 1 liya; production 60 (original paper) — ek
  channel ka rank-1 akela faisla na kare.
- **Absent = no contribution, no penalty** (inf-rank skip) — ek channel me na dikhna
  neutral hai. Iska doosra dhaar runnable-development me khud dikha: S7 dense-rank-3 +
  bm25-rank-8 (dono LOW) ne single-channel rank-1 ko haraa diya — both-lists-presence
  ka weight itna hai. Isliye **k*5 over-fetch bhi design hai**: candidate pool jitna
  bada, double-dippers utne zyada — pool size recall-vs-noise ka dial hai.

## 2. Retriever = seam discipline, retrieval me

`SearchIndex` Protocol (add_document/search) + `Retriever(*indexes)` — naya channel =
nayi class, Retriever untouched. Pehchana? **Ye tera EventBus/JobQueue/PaymentGateway
wala interface-seam hai, retrieval-shape me** (LLD Card 6 ka O; "the seam is the
design"). Course ka extensibility pitch (graph index? domain index? bas protocol
implement karo) = wahi migration-plan-as-interface beat jo HLD H12 me hai.

## 3. Tere repo me ye lesson pehle se SHIPPED hai — ek structural fark ke saath

P7 ka `rag.hybrid_*`: dense cosine + `bm25.scores` + `rrf_fuse(rankings, k=60)`. Fark
dekhne-layak: course document-OBJECTS fuse karta hai, tera `rrf_fuse` **stable KEYS
(row ids)** fuse karta hai — aur §4 ka pehla catch batata hai ye fark cosmetics nahi,
correctness hai.

## 4. Notebook ke teen catches (sirf paste se nahi dikhte — file se mile)

1. **`id(doc)` dedup = object-identity coupling.** Retriever ranks ko `id(doc)` se
   merge karta hai — tab hi chalta hai jab DONO indexes ko EXACT wahi dict object mila
   ho (notebook ka `.documents.append(document)`, no copy). **Self-caught proof:** is
   lesson ka pehla draft L23 ki defensive `dict()`-copy wali BM25Index use karta tha —
   fusion chupchap KABHI merge nahi hua (har entry single-channel; S10 do baar list me)
   aur asserts phir bhi pass ho gaye the — classic silent-quality bug. Fix + merge-proof
   asserts (S10 = 1/61+1/62 exact). Prod rule: **identity = stable key (row id /
   checksum), object id kabhi nahi** — tera `rrf_fuse` isi liye keys leta hai.
2. **Course ke `add_documents` me L20 ka bug LIVE hai:** `generate_embedding` ka
   default `input_type="query"` hai aur documents add karte waqt koi `input_type=
   "document"` pass NAHI hota — poora corpus query-tag se embed ho raha hai. Silent
   recall degradation, unke apne notebook me (L20 §4 exactly isi ke against tha).
3. **BM25 ka `exp(-0.1 × score)` "normalization":** score ko pseudo-distance banake
   VectorIndex ka lower-is-better interface naqal karta hai. Interface-uniformity ke
   liye theek, par RRF ke baad ZAROORAT hi nahi — fusion ranks use karta hai, scores
   discard. Ek transform jo sirf cosmetic hai = confusion ka source (aur 0.1 factor ek
   aur uncalibrated magic number — L22 §2 ki absolute-score baat phir se).

## 5. Self-drill

1. RRF formula likho aur course ka k=1 example hand se nikalo. k=60 kya badalta hai?
2. Score-mixing ke bajaye rank-fusion kyu? Kaunsi do properties ranks ko fuse-able
   banati hain jo raw scores me nahi?
3. `id(doc)` dedup kab silently fail hota hai, aur pehla draft is trap me kaise gira
   jabki asserts green the? Prod identity kya honi chahiye?
4. "Both-lists-low beats one-list-top" — ye RRF ka feature kab hai, bug kab? Candidate
   pool (k*5) ka is se kya rishta?
5. Notebook ke add_documents me kaunsa L20 bug live hai, aur wo kisi test me kyu nahi
   pakda jaayega?

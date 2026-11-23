# Lesson 22 — RAG implementation: the VectorIndex (store + search, in code)

> **Course module:** the five-step implementation (chunk → batch embed → VectorIndex →
> query embed → search-with-distances). **Runnable twins:**
> [`22_vector_index.py`](22_vector_index.py) (ZERO quota — course ka VectorIndex
> reimplemented, saare contracts asserted, ALL GREEN) ·
> [`22_vector_index_live.py`](22_vector_index_live.py) (report.md pe batch embed +
> top-2 with distances — Gemini, quota-gated, tera run §3-6).

---

## 1. L21 se naya kya hai — teen implementation decisions

Pipeline wahi hai; ye module teen ENGINEERING choices sikhata hai:

1. **Batch embedding.** `generate_embedding(chunks)` ab list leta hai — 15 chunks = EK
   request, 15 nahi. Round-trips bachte hain aur rate limits ka pehla pehra yahi hai
   (tera L19 twin bhi batch hi karta tha; voyage/gemini dono list lete hain).
2. **Embedding ke SAATH original text store karo.** Embeddings ONE-WAY hain — numbers
   se text decode nahi hota. Search ko TEXT lautana hai, isliye `add_vector(embedding,
   {"content": chunk})` — content (ya uska pointer/id) row ka hissa hai. Tera repo isko
   ulta karke karta hai: row (enrichment/policy chunk) primary hai, embedding us row ka
   EK COLUMN — same decision, DB-shaped.
3. **Search `(doc, distance)` lautata hai, ascending.** Distance = 1 − cosine similarity
   (L21) — vector-DB documentation isi vocabulary me hoti hai; chhota = closer.

## 2. Course ke results me chhipa hua sabak #1 — absolute score ka koi matlab NAHI

Course ka winner "distance 0.71" tha = similarity **0.29**. Itni "kam" similarity, phir
bhi SAHI answer — kyunki retrieval ka contract RANKING hai, absolute score nahi.
Embedding models ka similarity-scale apna-apna hota hai (Voyage ka 0.29-winner Gemini pe
0.6+ ho sakta hai — live twin me khud dekh).

**Iska production matlab tere repo me pehle se likha hai:** semantic cache ka 0.985
threshold `gemini-embedding-001` ke scale pe CALIBRATE hua number hai — model swap karo
(S10 ka "your-model" scenario) to threshold copy nahi hota, **re-validate hota hai**.
"Threshold model ka hai, concept ka nahi" — ye line interview me absolute-score confusion
ka ilaaj hai.

## 3. Sabak #2 — Methodology section ka #2 aana ACCIDENT nahi hai

Course ke top-2 me "Methodology" 0.72 pe aaya — software query pe! Kyun: ToC, Methodology,
Executive Summary jaise sections **sab topics ko chhoote hain, isliye har query se
thoda-thoda match karte hain** — retrieval MAGNETS. k=2 me ek slot aise generic section
ne kha liya = context budget ka waste, aur worst case me model confuse.

Course ka "scenarios where it doesn't perform as expected" teaser yahi hai. Counters
(spoiler, tere repo me already): exact-token channel (P7 BM25 + RRF — hybrid me generic
sections ki jeet mushkil), chunk-level filtering/reranking, aur sawaal-ke-shape ka
retrieval (walk-51 query rewrite). Ingest-side ka sasta fix bhi hai: boilerplate sections
ko index hi mat karo — par wo DOCUMENT guarantee maangta hai (L19 ki wahi line).

## 4. VectorIndex vs "real" vector database — kya kharid rahe ho

Zero-quota twin ki ~20 lines = poora functional store. Pinecone/Qdrant/pgvector isme
jo JODTE hain: **ANN indexing** (HNSW/IVF — exact ranking ki jagah approximate, sub-linear
time), **persistence + replication**, **metadata filtering** (`WHERE user_id = ...` —
tere auth-scoped retrieval ka unka version), **upserts at scale**. Jab tak corpus chhota
hai, brute-force exact + SQLite (tera `rag.py`) zyada SIMPLE aur zyada DEBUGGABLE hai —
§3-7 ki standing call, ab class ke saath demonstrate ki hui.

## 5. Tere project se rishta

- `rag.py` ka `search_similar_*` == `VectorIndex.search` with SQLite as `_rows` — aur
  uske upar jo course ke paas nahi hai: task_type asymmetry (L20), auth-scoping,
  degrade-not-fail (embed down → BM25 resurrection), earned citations.
- **Magnitude-invariance asserted** (zero-quota twin): raw vs normalized rows → identical
  distances. Normalization ka asli customer dot-product-SHORTCUT hai (aur MRL truncation
  uska dushman — L20); cosine ko farak nahi padta.
- Batch embedding ka repo echo: P2 ingest chunks ko batch me embed karta hai; walk-3 ka
  "ek embed, do kaam" (cache + retrieval) is lesson ka query-side cousin.

## 6. Self-drill

1. `add_vector` me original text kyu store hota hai — embeddings se wapas text kyu nahi
   nikal sakte, aur tera repo yahi decision kis ulte shape me leta hai?
2. Course ka winner similarity 0.29 tha. Ye "kam" number problem kyu NAHI hai — aur kaunsa
   tera shipped number model-swap pe re-validate karna padega, kyu?
3. Methodology section software-query pe #2 kyu aaya? Is class ke sections ka naam kya
   rakha hai, aur tere stack ke do counters bolo.
4. Batch embedding kya bachata hai? Rate-limit angle bolo.
5. ~20-line VectorIndex se Pinecone/pgvector tak jaane par EXACTLY kya kharidte ho —
   chaar cheezein — aur kab tak nahi kharidna chahiye?

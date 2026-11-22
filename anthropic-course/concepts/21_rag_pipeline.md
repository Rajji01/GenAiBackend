# Lesson 21 — The complete RAG pipeline (6 steps, cosine similarity)

> **Course module:** the step-by-step RAG walkthrough (L19 chunks + L20 embeddings ko
> jodke). **Runnable twins:** [`21_rag_pipeline.py`](21_rag_pipeline.py) (ZERO quota —
> course ke toy-model numbers re-derived + asserted, **ek course slip pakdi**: medical
> similarity 0.398 nahi, unke apne vectors se **0.434** nikalta hai) ·
> [`21_rag_pipeline_claude.py`](21_rag_pipeline_claude.py) (LIVE E2E: report.md →
> Gemini embed → cosine top-1 → XML prompt → **Claude** answer; dono keys, tera run §3-6).

---

## 1. Chhe steps — aur unke beech ki EK load-bearing line

chunk → embed → store → *(pause)* → query-embed → similarity search → prompt+generate.

Course ki sabse important line woh "At this point, we pause" hai: **steps 1–3 INGEST-time
hain, steps 4–6 QUERY-time.** Ye split hi RAG ka economics hai — documents EK baar embed
hote hain, queries har baar sirf APNA embedding kharidti hain. Tere repo me yahi split
naam se exist karta hai: P2 `/policies/ingest` (steps 1–3, checksum-idempotent) vs
`_enrich_and_persist`/chat retrieval (steps 4–6). Chunk-params badalne ka matlab bhi ab
dikh jaata hai: ingest-side ka kaam REDO hota hai (S9 ka re-run-the-dump lever).

## 2. Toy model imla hai, geometry nahi

"Dim 1 = medical-ness, dim 2 = software-ness" — pedagogical fiction (L20 §2: real dims
learned-not-labeled). Par 2D me jo GEOMETRY dikh rahi hai wo real hai: normalize karne ke
baad har text **unit circle pe ek POINT** hai, aur similarity = unke beech ka ANGLE.
3072 dims me wahi cheez hai, bas circle ki jagah hypersphere. Toy ke numbers runnable me
exact re-derive hote hain — aur unka vocabulary-swap (medical text me "bug", software
text me "infection vectors") L19 ka contamination point miniature me hai: shabd overlap
karte hain, MEANING alag hai — isi liye keyword search haarti, cosine jeet jaati.

## 3. Cosine similarity — chaar anchor, ek distance

- `+1` same direction · `0` perpendicular (unrelated) · `−1` opposite · range [−1, 1].
- **Cosine distance = 1 − similarity** (0 = closest) — vector-DB docs isi me bolte hain;
  conversion yaad na ho to ranking ulti padh loge.
- Unit vectors pe **cosine == dot product** (denominator 1×1) — asserted in the runnable.
  Aur yahi L20 ke MRL gotcha ka doosra chehra: truncation norm todti hai, to dot-shortcut
  bhi tod deti hai. `rag.py` ka explicit-norm cosine dono cases me sahi rehta hai.
- **Course slip pakdi (re-derive, don't recall):** query·medical unke apne normalized
  vectors se 0.434 aata hai; unka likha 0.398 kisi aur raw pair ka hoga. Runnable assert
  karta hai 0.434 — jaise walk-37 me Koko ka canonical answer khud se nikala tha.

## 4. "Vector database" — is scale pe ek list + ek sort

Step 3 ka "specialized database" at toy/corpus scale = pure python `sorted(by cosine)` —
exactly jo tera `rag.py` SQLite rows pe karta hai (§3-7: smallest infrastructure).
Specialization TAB kharidte ho jab brute-force compare mehenga ho jaye: ANN indexes
(HNSW/IVF) exact ranking ko thodi recall ke badle sub-linear time me approximate karte
hain — **named, not built**; pgvector P7-AWS ka planned rung hai. Interview beat: *"vector
DB ek optimization hai, RAG ka requirement nahi — requirement embeddings + ek similarity
function hai."*

## 5. Step 6 ki chuppi — retrieval ke baad bhi jawab GALAT ho sakta hai

Course ka jeeta hua chunk user ke sawaal ka **jawab carry hi nahi karta** ("how many bugs
FIXED?" — section sirf "studying infection vectors" bolta hai; report.md version "40%
reduction" deta hai, count nahi). Retrieval sirf *sabse-kam-door* chunk laata hai —
"closest" ≠ "sufficient". Iske aage do cheezein chahiye jo course yahan skip karta hai:

1. **Prompt me permission-to-refuse:** "If the excerpt does not contain the answer, say
   so" — live twin me daala hai; iske bina model ko complete-the-pattern pressure number
   bana deta hai.
2. **Faithfulness eval** (walk-10 `faithfulness.py`): kya answer context pe TIKA? — yahi
   is gap ka systematic version hai. Aur earned citations (P2/P3) pakka karte hain ki jo
   cite hua wo SACH me retrieve hua tha.

XML tags (`<user_question>` / `<report>`) bhi note karo — untrusted document text FRAMED
hai, instructions se alag: tere data-not-instructions rule ka course-side echo.

## 6. Tere project se rishta (ab poora loop naam-ba-naam)

| Course step | Tera shipped code |
|---|---|
| 1 chunk | `chunker.py` (L19) |
| 2 embed | `rag.embed_text` task_type-tagged (L20) |
| 3 store | SQLite rows + embeddings column (no vector DB, §3-7) |
| 4 query embed | one embed, reused — cache lookup + retrieval (walk 3) |
| 5 similarity | explicit-norm cosine + **P7 hybrid** (BM25+RRF — cosine ka exact-token blind spot) |
| 6 prompt+generate | context assembly (walk 78: order-is-policy, caps, framing) + earned citations |

Course ka pipeline = tera P1-W3 wala pehla RAG; tera repo har step pe iske upar ek
hardening rung rakh chuka hai — interview me ladder isi order me bolo.

## 7. Self-drill

1. Ingest-time vs query-time split kahan hai, aur kaunsa step kis time bucket me? Chunk
   params badalne par kya redo hota hai?
2. Cosine distance 0.02 ka matlab? Aur unit vectors pe dot==cosine kyu — truncation ke
   baad kyu nahi?
3. Course ka 0.398 galat kyu tha — tum kaise verify karoge (formula likho, unke vectors
   se chala ke)?
4. "Closest chunk ≠ sufficient chunk" — is gap ke against tere stack ke TEEN defenses
   kya hain (prompt-level, eval-level, citation-level)?
5. Vector DB kab kharidoge? ANN index exact search se kya trade karta hai?

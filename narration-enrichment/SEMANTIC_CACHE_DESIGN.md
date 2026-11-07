# Semantic Cache — design note (the cost + latency lever)

**Arc:** §3-12 self-walk (prod-ready technique). **Module:** `src/narration_enrichment/semantic_cache.py`.
**Wired into:** `_enrich_and_persist` in `main.py`; **dashboard:** `GET /ops/cache`.

---

## 1. The problem (easy way)
Bank narrations **repeat**. The same "UPI/P2M/.../SWIGGY BANGALORE/Payment" shape arrives again and
again. Every repeat currently pays for a full LLM call — money + latency — to re-derive an answer we
*already computed once*. That's waste.

## 2. The idea
Before the expensive generative call, ask: **"have we already enriched a narration that's
near-identical to this one?"** If yes, return that stored answer instantly — no LLM.

```
                 POST /enrich "UPI/.../SWIGGY/Payment"
                                  │
                        normalize + embed (query vector)
                                  │
                   ┌──────────────┴───────────────┐
                   │   semantic_cache.lookup()     │
                   │   cosine vs past enrichments  │
                   └──────────────┬───────────────┘
                     best score ≥ 0.985 ?
                   ┌──────────────┴───────────────┐
                 YES                               NO
                   │                                │
          return CACHED result            rate limiter → breaker → LLM
          (no LLM, no limiter,            → persist (+embedding) → return
           no breaker)  ⚡cheap+fast
```

## 3. Why it's cheap to add here (reuse, don't rebuild — §3-7)
Two things `/enrich` *already* has make this almost free:
- the **query embedding** `_enrich_and_persist` already computes for RAG (one embed call, now reused), and
- the **past `EnrichmentRecord`s + their embeddings** the RAG layer already persists.
No new table, no second embedding call. The cache is a strict sibling of RAG retrieval: RAG asks
"show me things *like* this" (floor 0.70, top-3, as prompt context); the cache asks "is there one
*almost identical* (≥ 0.985)?" and if so skips the model entirely.

## 4. The decisions (prod guardrails)
| Decision | Choice | Why |
|---|---|---|
| Threshold | **0.985** (very high) | A false hit = a WRONG answer served silently. Near-identical only. Tunable. |
| Ordering | after embed, **before** limiter/breaker/LLM | a hit should cost nothing downstream |
| Source | successful persisted enrichments (200s) | never cache a failure |
| Failure mode | **degrade-not-fail** | any lookup error → counted as miss, normal path runs; cache can't turn a 200 into a 500 |
| Embed outage | `query_embedding=None` → miss | no vector ⇒ no semantic match ⇒ normal path |
| Observability | `GET /ops/cache` hit-rate | hit-rate is the money metric (every hit = 1 LLM call + latency saved) |

## 5. When NOT to cache / honest limitations
- **policy_citations not reproduced** on a hit (retrieval skipped). Near-identical text gets the
  stored base classification; a policy-override case with materially different text won't clear 0.985.
- **No TTL / no bust on new policy ingest** — a fresh policy that would change an answer won't
  invalidate an already-cached near-duplicate. OK at this volume; at-scale fix = a cache version
  keyed on the policy-corpus checksum.
- **In-process counters** (reset on restart, single process) — same scope as the rate limiter.

## 6. Related concepts (for the interview)
- **Exact cache vs semantic cache:** exact = hash the input, O(1), zero false hits, but misses
  near-duplicates. Semantic = embed + cosine, catches paraphrases, needs a threshold + risks false
  hits. (Here the 0.985 bar makes semantic behave almost like exact while still catching
  whitespace/case variants — which the walk-1 `normalize_narration` also helps collapse.)
- **Response cache (this) vs prompt cache:** this caches the *answer*; prompt caching (Anthropic/
  Gemini context caching) caches the *input prefix's compute*. Complementary.
- **Cache invalidation** — "one of the two hard problems." Here: deliberately none (flagged), with
  the checksum-versioning path named.

## 7. Interview questions
1. How would you cut LLM cost/latency for a high-repeat workload? (→ semantic cache; the threshold tradeoff)
2. Exact vs semantic caching — when each, and the risk of semantic? (false hit = wrong answer; set a strict threshold)
3. Where in the request pipeline does the cache check sit, and why there? (after embed, before limiter/breaker/LLM)
4. How do you keep the cache from turning a bug into an outage? (degrade-not-fail; errors → miss)
5. What's the hardest part of caching here? (invalidation — stale answers after a policy change; the versioning fix)
6. How do you know the cache is worth it? (`/ops/cache` hit-rate; cost-per-completed-task, not per-request)

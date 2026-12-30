# interview-prep/ â€” the job-readiness hub

**Owner:** Rajat Agrawal Â· **Started:** 2026-10-25 Â· **Maintained by:** Jarvis each self-walk

This folder exists because of a direction Rajat set on **2026-10-25**:

> "ab ai specific chize jaise forward deployed engineer ya genai roles or interview
> preparations hld lld dsa ki preparation ache se krni hai â€” tu self walk to krta rah
> par ab mere project ko **real time soch, real time problems**." â†’ "dono krna hai ache se."

Translation into a working rule: **the self-walk now has two jobs, not one** â€” and both
run every walk, neither gets dropped. See `AGENTS.md` Â§3 rule **Â§3-12** (the binding
version of this). This README is the operating manual + the index.

---

## The dual mandate (what every self-walk now does)

### Job A â€” advance + harden the project as a LIVE production system
Not just "next roadmap phase." Before picking a unit, ask the **prod-reality questions**:

- Ye cheez 3 baje raat ko kaise todegi? Kaun paged hoga, kya dashboard dekhega?
- Customer ka data **ganda** aaya to? (missing fields, wrong currency, 10Ã— size, PDF scan)
- Scale/cost/latency ceiling kahan hai? Pehle kya phatega â€” DB, queue, token-budget, p99?
- Agar ye upstream (Gemini / SQS / DB) **down** ho jaaye â€” degrade ya die?

The Hardening arc (P5.5) was a one-time pass. **From 2026-10-25 that lens is permanent** â€”
every walk picks work that closes a *real prod gap*, not only a feature. "Real time soch,
real time problems" = this.

### Job B â€” mine the work for interview artifacts (4 pillars)
Every walk leaves **at least one concrete deposit** in this folder, in addition to its
project deposit. The four pillars, each its own file:

| Pillar | File | What it is |
|---|---|---|
| **FDE** â€” Forward Deployed Engineer | [`FDE.md`](FDE.md) | Customer-deployment framing of the platform â€” messy data, policy variance, SLA/cost, demo narrative, the FDE-specific interview shapes |
| **GenAI roles** | [`GENAI.md`](GENAI.md) | RAG / agentic / eval / multi-model depth in interview-Q shape. Cross-links to `NARRATION_STUDY.html`'s per-day Qs |
| **HLD + LLD** | [`HLD.md`](HLD.md) Â· [`LLD.md`](LLD.md) | System-design walkthroughs (per phase) + design-pattern catalog mapped to real code in this repo |
| **DSA** | [`dsa/`](dsa/) | Algorithmic prep â€” pattern-wise, solved problems + notes. The one pillar that does NOT come from the project, so it runs as its own thread |
| **Frontier signal (stay-current)** | [`FRONTIER_SIGNAL.md`](FRONTIER_SIGNAL.md) | **What Anthropic/OpenAI/DeepSeek/GDM engineers are publishing RIGHT NOW (snapshot 2026-12-31)** — 10 sourced items, the FDE-hiring signal distilled, and the gap map: frontier claim → already-shipped-here (walk/module named) / buildable / honestly out of scope + 5 rehearsable one-liners. Refresh on research walks |
| **Master study (ALL pillars)** | [`MASTER_STUDY.html`](MASTER_STUDY.html) | **The cross-pillar revision companion (2026-12-30)** â€” 18 topic cards + rapid-fire: concept (easy Hinglish) + inline-SVG flow diagram + REAL repo code snippet + "interview mein bol" + cross-questions WITH answers. Read this first before any interview; deep dives stay in the four pillar files |

**Rotation rule:** don't hammer one pillar. Across consecutive walks, touch all four so
none goes stale. A walk's deposit can be small (one scenario, one walkthrough, one pattern
entry, one solved DSA problem) â€” rule Â§3-11's "small is fine" applies here too.

---

## How this folder relates to what already exists

This does **not** replace the per-track study files â€” it sits above them:

- `narration-enrichment/NARRATION_STUDY.html` + `ticketing-platform/TICKET_STUDY.html`
  = **per-day, per-track** interview Qs (rule Â§3-11). Granular, tied to one commit.
- **`interview-prep/`** = **cross-track, role-shaped** prep. An interviewer doesn't ask
  "P4 Day 3" â€” they ask "design an async pipeline" / "deploy this for our customer" /
  "reverse a linked list." This folder is organised by *how the question gets asked*.

When a pillar file would just duplicate a STUDY entry, **link to it** instead of copying
(no fragmentation â€” rule Â§3-7).

---

## Status snapshot (keep current)

| Pillar | Seeded | Depth | Last touched |
|---|---|---|---|
| FDE | âœ… anchor + S1â€“S17 (S11 the skeptic's objection map, S12 the handover playbook, S13 day-0 discovery, S14 the safe-model-rollout ladder, S15 the retention inventory, S16 the abstention story, S17 the improvement loop as renewal artifact) + the embed family of SEVEN (demo/runbook/cost/runsheet/SLO/security/pilot) + the embedded-update story | solid | 2026-11-28 |
| GenAI | âœ… topic map + LangChain Rosetta + cards (incl. structured-outputs ladder, w69; safe change management â€” shadow + prompt versions, w121â€“122; contextual retrieval + quantization, w131â€“132; diversity-vs-relevance / MMR stage ladder, w137; **multi-agent orchestration â€” the 90%-win/15Ã—-cost trade + durable-execution discipline ladder, w161**) + **`GENAI_STUDY.html`** (basicsâ†’advanced, **33 cards**) | solid | 2026-12-30 |
| HLD | âœ… H1â€“H27 walkthroughs (H22 the 0â†’1M ladder, H23 distributed cache, H24 typeahead, H25 LLM-monitoring pyramid, H26 backfill/reprocessing, H27 RAG feedback loop) + all 3 estimation drills | solid | 2026-11-28 |
| LLD | âœ… pattern catalog (+Facade) + Cards 1â€“24 (CHM, rate limiter, scheduled jobs, cache, webhook receiver, SOLID, idempotent consumer, ops levers, audit log, state machines, flaky-API wrapper, testability, list-endpoint, notification system, ID generator, doc-ingestion, concurrency table, parking lot, Splitwise, logging framework, transactional KV store, schema evolution, bulk/batch endpoint, unreliable-extractor contract) | solid | 2026-11-28 |
| DSA | âœ… plan + pattern list | **25 solved** (LRU; Top-K; Hit Counter; Hash Ring; Bloom; Intervals Ã—3; Rotated Search; Daily Temperatures; Group Anagrams; Reverse + Floyd; Kth Largest; Islands; Course Schedule; Rotten Oranges; LC3 window; Subarray Sum = K; Validate BST; Coin Change; LCA Ã—2; Combination Sum; Jump Game Ã—2; House Robber Ã—2; Trie; Word Break; Non-overlapping Intervals â€” Java, run-verified; **ALL 12 patterns open**) | 2026-11-28 |

The project itself is the evidence base: narration P1â€“P7 + Hardening (360 tests),
ticketing Weeks 1â€“4. Full state in `AGENTS.md` Â§4.


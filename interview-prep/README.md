# interview-prep/ — the job-readiness hub

**Owner:** Rajat Agrawal · **Started:** 2026-10-25 · **Maintained by:** Jarvis each self-walk

This folder exists because of a direction Rajat set on **2026-10-25**:

> "ab ai specific chize jaise forward deployed engineer ya genai roles or interview
> preparations hld lld dsa ki preparation ache se krni hai — tu self walk to krta rah
> par ab mere project ko **real time soch, real time problems**." → "dono krna hai ache se."

Translation into a working rule: **the self-walk now has two jobs, not one** — and both
run every walk, neither gets dropped. See `AGENTS.md` §3 rule **§3-12** (the binding
version of this). This README is the operating manual + the index.

---

## The dual mandate (what every self-walk now does)

### Job A — advance + harden the project as a LIVE production system
Not just "next roadmap phase." Before picking a unit, ask the **prod-reality questions**:

- Ye cheez 3 baje raat ko kaise todegi? Kaun paged hoga, kya dashboard dekhega?
- Customer ka data **ganda** aaya to? (missing fields, wrong currency, 10× size, PDF scan)
- Scale/cost/latency ceiling kahan hai? Pehle kya phatega — DB, queue, token-budget, p99?
- Agar ye upstream (Gemini / SQS / DB) **down** ho jaaye — degrade ya die?

The Hardening arc (P5.5) was a one-time pass. **From 2026-10-25 that lens is permanent** —
every walk picks work that closes a *real prod gap*, not only a feature. "Real time soch,
real time problems" = this.

### Job B — mine the work for interview artifacts (4 pillars)
Every walk leaves **at least one concrete deposit** in this folder, in addition to its
project deposit. The four pillars, each its own file:

| Pillar | File | What it is |
|---|---|---|
| **FDE** — Forward Deployed Engineer | [`FDE.md`](FDE.md) | Customer-deployment framing of the platform — messy data, policy variance, SLA/cost, demo narrative, the FDE-specific interview shapes |
| **GenAI roles** | [`GENAI.md`](GENAI.md) | RAG / agentic / eval / multi-model depth in interview-Q shape. Cross-links to `NARRATION_STUDY.html`'s per-day Qs |
| **HLD + LLD** | [`HLD.md`](HLD.md) · [`LLD.md`](LLD.md) | System-design walkthroughs (per phase) + design-pattern catalog mapped to real code in this repo |
| **DSA** | [`dsa/`](dsa/) | Algorithmic prep — pattern-wise, solved problems + notes. The one pillar that does NOT come from the project, so it runs as its own thread |
| **Project pitches (open EVERY interview)** | [`PITCHES.md`](PITCHES.md) | "Walk me through your project" — one rehearsable 60-second pitch per GOAL project + the cross-Qs each invites + **drill mode: 23 flashcards, 4 rounds (walk 192)** + which project to LEAD with by role + the 10-second version of everything (walk 186) |
| **Master study (ALL pillars)** | [`MASTER_STUDY.html`](MASTER_STUDY.html) | The cross-pillar revision companion (walks 157–168 parallel deposit; refreshed walk 190): **21 topic cards + 25 rapid-fire**, every card = Hinglish concept + diagram/table + real repo code + cross-questions WITH answers. Walk-190 adds: EvalOps closed loop (mining/compare), P-V evidence lie-detector + review loop, context-rot clearing |
| **Frontier signal (stay-current)** | [`FRONTIER_SIGNAL.md`](FRONTIER_SIGNAL.md) | What Anthropic/OpenAI/DeepSeek/GDM engineers published Nov–Dec 2026 + the gap map vs THIS repo (already-shipped / buildable / out-of-scope) + interview one-liners. Refreshed on Rajat's frontier-research asks (§3-16b) |

**Rotation rule:** don't hammer one pillar. Across consecutive walks, touch all four so
none goes stale. A walk's deposit can be small (one scenario, one walkthrough, one pattern
entry, one solved DSA problem) — rule §3-11's "small is fine" applies here too.

---

## How this folder relates to what already exists

This does **not** replace the per-track study files — it sits above them:

- `narration-enrichment/NARRATION_STUDY.html` + `ticketing-platform/TICKET_STUDY.html`
  = **per-day, per-track** interview Qs (rule §3-11). Granular, tied to one commit.
- **`interview-prep/`** = **cross-track, role-shaped** prep. An interviewer doesn't ask
  "P4 Day 3" — they ask "design an async pipeline" / "deploy this for our customer" /
  "reverse a linked list." This folder is organised by *how the question gets asked*.

When a pillar file would just duplicate a STUDY entry, **link to it** instead of copying
(no fragmentation — rule §3-7).

---

## Status snapshot (keep current)

| Pillar | Seeded | Depth | Last touched |
|---|---|---|---|
| FDE | ✅ anchor + S1–S20 (S18 doc-AI-is-a-workflow-product — the review queue as product sense, walks 169–176; S11 the skeptic's objection map, S12 the handover playbook, S13 day-0 discovery, S14 the safe-model-rollout ladder, S15 the retention inventory, S16 the abstention story, S17 the improvement loop as renewal artifact) + the embed family of SEVEN (demo/runbook/cost/runsheet/SLO/security/pilot) + the embedded-update story | solid | 2026-12-31 |
| GenAI | ✅ topic map + LangChain Rosetta + cards (incl. structured-outputs ladder, w69; safe change management — shadow + prompt versions, w121–122; contextual retrieval + quantization, w131–132; diversity-vs-relevance / MMR stage ladder, w137; **multi-agent orchestration — when sub-agents earn their 15×, w161**; **the 4-tier eval taxonomy — "which of the four?", w206**) + **`GENAI_STUDY.html`** (basics→advanced, **34 cards**) + `MASTER_STUDY.html` + `FRONTIER_SIGNAL.md` | solid | 2027-01-02 |
| HLD | ✅ H1–H29 walkthroughs (H22 the 0→1M ladder, H23 distributed cache, H25 LLM-monitoring pyramid, H26 backfill, H27 RAG feedback loop, H28 doc-intelligence pipeline, H29 one-box→N-replica inventory) + all 3 estimation drills | solid | 2027-01-02 |
| LLD | ✅ pattern catalog (+Facade) + Cards 1–26 (CHM, rate limiter, scheduled jobs, cache, webhook receiver, SOLID, idempotent consumer, ops levers, audit log, state machines, flaky-API wrapper, testability, list-endpoint, notification system, ID generator, doc-ingestion, concurrency table, parking lot, Splitwise, logging framework, transactional KV store, schema evolution, bulk/batch endpoint, unreliable-extractor contract, crash-safe agent executor, distributed lock/lease + fencing) | solid | 2027-01-02 |
| DSA | ✅ plan + pattern list | **28 solved** (LRU; Top-K; Hit Counter; Hash Ring; Bloom; Intervals ×3; Rotated Search; Daily Temperatures; Group Anagrams; Reverse + Floyd; Kth Largest; Islands; Course Schedule; Rotten Oranges; LC3 window; Subarray Sum = K; Validate BST; Coin Change; LCA ×2; Combination Sum; Jump Game ×2; House Robber ×2; Trie; Word Break; Non-overlapping Intervals; Task Scheduler; Union-Find; Sliding Window Max — Java, run-verified; **ALL 12 patterns open**) | 2026-11-28 |

The project itself is the evidence base: narration P1–P7 + Hardening (360 tests),
ticketing Weeks 1–4. Full state in `AGENTS.md` §4.

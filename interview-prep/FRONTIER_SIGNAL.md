# FRONTIER_SIGNAL.md — frontier-lab engineering signal, mined for THIS repo

**Why this file (Rajat, 2026-12-31):** "net se / LinkedIn se Anthropic, OpenAI, DeepSeek ke
latest articles padh — taki mai unke AI engineer / FDE / GenAI / model engineer se aage nikal
jaun." This is the standing deposit: what the frontier labs are publishing, what their
engineers are valued for, and — the payoff — the gap map against what this repo has already
shipped. Refresh cadence: whenever a research walk touches frontier material.

*Snapshot date: 2026-12-31. Every claim links its source.*

---

## §1 What the frontier labs shipped/wrote (recent, as surfaced Dec 2026)

| # | Lab | What | Why it matters |
|---|---|---|---|
| 1 | Anthropic | [Effective harnesses for long-running agents](https://anthropic.com/engineering/effective-harnesses-for-long-running-agents) — agents work in discrete sessions with no memory; the harness must leave **artifacts that bridge sessions** (clean env after each change, git as the revert/recovery lever); compaction alone falls short | The "trail is the memory" thesis from THEIR side — checkpointing + resumability is what separates a demo agent from a production one |
| 2 | Anthropic | [Code execution with MCP](https://www.anthropic.com/engineering/code-execution-with-mcp) — agents write CODE against MCP servers instead of direct tool calls: load tools on demand, **filter data before it reaches the model**, intermediate results to files | Token cost/latency drops, but you now run sandboxed agent-generated code — a new blast-radius trade |
| 3 | Anthropic | [Claude Managed Agents](https://claude.com/blog/building-with-claude-managed-agents) — agent-as-a-service APIs; prototype→launch in days across coding/finance/support/legal | The labs are productizing the HARNESS layer — the differentiator moves to governance, evals, and domain custody (what this repo builds) |
| 4 | Anthropic (FDE team) | [How Anthropic's engineers turn ideas into AI agents](https://claude.com/blog/how-anthropics-engineers-turn-ideas-into-ai-agents) — a five-phase, 13-step idea→production path; build phase includes **running the agent in shadow mode next to the team that does the work today** | Shadow-first rollout is the FDE playbook in public — exactly the walk-121 shadow.py posture |
| 5 | OpenAI | [A practical guide to building agents](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf) + [From experiments to deployments whitepaper (11/25)](https://cdn.openai.com/business-guides-and-resources/from-experiments-to-deployments_whitepaper_11-25.pdf) — start single-agent, limit tools per agent, iterate instructions before adding agents | "When NOT to multi-agent" from the lab itself — matches P6's 3-condition framework and P-II's budgeted escalation |
| 6 | OpenAI | [Production agent harness design — beyond model quality](https://www.infoq.com/presentations/ai-agent-harness/) ([summary](https://www.zenml.io/llmops-database/production-agent-harness-design-beyond-model-quality)) — production agents fail for reasons beyond hallucination; the harness (state, retries, budgets, observability) decides reliability | "Better models don't fix every agent failure" ([Arize recap](https://arize.com/blog/why-better-models-dont-fix-every-agent-failure/)) — the harness IS the engineering job |
| 7 | DeepSeek | [DeepSeek-V4: million-token context](https://huggingface.co/blog/deepseekv4) ([paper](https://huggingface.co/papers/2606.19348)) — CSA (4× KV compression + sparse selection) + HCA (128×); at 1M tokens ~27% FLOPs and ~10% KV cache vs V3.2 | Long context keeps getting cheaper — but the labs still ship RETRIEVAL + context engineering, because attention over 1M tokens ≠ grounded answers ([NVIDIA follow-up: the indexer is still the decode bottleneck](https://research.nvidia.com/labs/nemotron/spin/)) |
| 8 | Google DeepMind | [Model behavior as an engineering discipline (Melvin Johnson Q&A)](https://blog.google/innovation-and-ai/models-and-research/google-deepmind/gemini-post-training-qa-melvin-johnson/) — train agents to **flag what they couldn't verify and admit when stuck**; sandbox + permission limits; dogfood at 100k-engineer scale | The honesty-as-a-feature posture — this repo's earned-citations / verdict-None-never-faked discipline is the same move at app layer |
| 9 | Google Cloud | [Lessons in accelerating foundation-model upgrades](https://cloud.google.com/blog/products/compute/lessons-in-accelerating-foundation-model-upgrades) — manual re-testing per model version doesn't scale; build flexible architectures + prompt-guided migration | Model churn is a permanent operating condition — eval gates + router seams are the insurance (P-IV + walk-110's eval-before-tuning rung) |
| 10 | Industry (FDE market) | FDE postings up ~800% Jan–Sep 2025 ([The New Stack](https://thenewstack.io/why-the-forward-deployed-engineer-is-techs-hottest-job/)), ~729% YoY to Apr 2026 ([eWeek](https://www.eweek.com/news/openai-anthropic-cohere-ai-hiring/)); Anthropic lists FDE + Applied AI tracks ([paraform guide](https://www.paraform.com/insights/forward-deployed-ai-engineer)) | The role this repo targets is the fastest-growing job shape in AI — and its interview is artifact-driven, not leetcode-driven |

## §2 What their engineers are hired/valued for right now

Distilled from the FDE/hiring signal ([The New Stack](https://thenewstack.io/forward-deployed-engineer-fde-openai-google/), [KDnuggets](https://www.kdnuggets.com/7-steps-to-become-a-forward-deployed-engineer-in-2026), [hashnode 2026 guide](https://hashnode.com/blog/a-complete-2026-guide-to-the-forward-deployed-engineer)):

- **Bridge, not builder-only:** model → working production outcome INSIDE a customer's messy
  environment; part engineer, part consultant, part product translator.
- **The artifact habit:** runbooks, demos, cost models, eval sets, go-live runsheets — the
  embed leaves THINGS, not advice (this repo's embed-family thesis, independently confirmed).
- **Harness engineering over model engineering** (OpenAI #6): state machines, budgets,
  retries, observability, degrade paths — "beyond model quality."
- **Shadow-first delivery** (Anthropic #4): run beside the incumbent process, measure
  agreement, flip on evidence.
- **Scoping under ambiguity:** interviews test decomposition of underspecified problems +
  stakeholder-conflict behaviorals — design papers and honesty ledgers ARE the rehearsal.
- **Eval literacy as the differentiator:** every lab's guidance lands on "evals gate
  releases"; owning an eval platform (P-IV) is ahead of the curve, not level with it.

## §3 Gap map vs THIS repo

| Frontier signal | Status here | Evidence / next walk |
|---|---|---|
| Session-bridging artifacts, resumable agents (#1) | ✅ SHIPPED | deep-research P4 (walk 157): checkpoint-then-execute, trail-is-memory, single-writer resume via executor_token CAS + `--steal` — the harness article's thesis, test-pinned |
| Clean-env + revert lever (#1) | ✅ equivalent | raw-vs-derived store splits (P2 S3 docs, doc-intel `document_blobs` walk 170) = replay levers; git-as-recovery is the repo's own workflow |
| Code-execution-with-MCP (#2) | 🔶 BUILDABLE, deliberately deferred | mcp-hub is read-only v1 BY DESIGN (P-III decision #3); the "agent writes code against the hub" rung = a sandboxed-executor backend — needs a sandbox story first; honest trigger: when tool-call volume makes per-call tokens the bottleneck |
| Managed-agents layer (#3) | ✅ the complement | We build what their factory does NOT ship: per-key auth/budgets/audit (mcp-hub), custody ladders (P4/doc-intel), domain evals (P-IV ×4 customers) — the "left to the implementer" gap IS the portfolio thesis |
| Shadow-mode delivery (#4) | ✅ SHIPPED | `shadow.py` walk 121 + `/ops/shadow` agreement rate; FDE.md S14 safe-rollout ladder — same 13-step playbook beat |
| Start single-agent, limit tools (#5) | ✅ SHIPPED as discipline | P6 "when NOT to agent" 3-condition framework; lead-enrichment walk 155 (budget in CODE, deliberately no loop); role-scoped menus everywhere |
| Harness-beyond-model-quality (#6) | ✅ the repo's spine | breakers/budgets/leases/outbox/status machines across all tracks; PROD_HARDENING.md catalog |
| Million-token context economics (#7) | ✅ the right side of the trade | GENAI.md 1M-context trap-Q (walk 78): long context makes RAG cheaper to be sloppy with, not obsolete; quantization bench walk 131 = the memory-cost instinct, measured |
| Honesty as trained behavior (#8) | ✅ app-layer twin | earned citations (P2 D5 → P-II synthesizer), verdict-None-never-faked (drift/stats/calibration), PARSE_FAILED named states (doc-intel walk 171) |
| Model-upgrade migration (#9) | ✅ SHIPPED | router seams (P7 D4), prompt_registry versioning (walk 122), eval-gated cutover (FDE.md S10); evalops `compare` = the regression referee |
| FDE artifact-driven interviews (#10) | ✅ the whole hub | interview-prep/ 5 pillars + MASTER_STUDY + this file |

**Net verdict:** one genuinely new buildable rung surfaced — **code-execution against the hub
(sandboxed)** — and it is correctly deferred until a sandbox story exists. Everything else the
labs published this quarter, this repo already practices with test-pinned evidence. Staying
ahead now = deepening P-V + closing [Rajat] live legs, not chasing a missing primitive.

## §4 Interview one-liners (rehearsable)

1. "Anthropic's harness post says long-running agents need artifacts that bridge sessions —
   my deep-research worker does exactly that: the trail IS the memory, and resume re-executes
   at zero new LLM spend with a CAS single-writer token."
2. "OpenAI's own guide says start single-agent and limit tools — my dispute agent documents
   WHEN not to agent, and my lead-enrichment build moved the 'call exactly once' prompt-beg
   into code."
3. "Their FDE playbook runs agents in shadow mode next to the incumbent team — I shipped
   shadow-mode eval with an agreement-rate endpoint before I read their playbook."
4. "DeepSeek made a million tokens 10× cheaper — which makes retrieval MORE important, not
   less: long context makes it cheaper to be sloppy; my eval gates measure whether context
   actually earned its place."
5. "Every lab landed on the same sentence — evals gate releases. I didn't just adopt that,
   I built the eval platform, and four of my own projects are its dogfood customers in CI."

---
*Sources: linked inline above. Companion: [GENAI.md](GENAI.md) (topic depth),
[FDE.md](FDE.md) (scenario bank), GOAL.md §2 (the researched bar).*

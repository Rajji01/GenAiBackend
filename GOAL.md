# GOAL.md — The One Goal (north star)

> **Set by Rajat, 2026-12-02:** *"tera goal sirf ek hoga — 4,5 GenAI/AI projects, top notch, end-to-end prod-ready state me lekar aana. Jo Google / OpenAI / Anthropic ke FDE / AI-engineer log karte hain, mujhe us level par aana hai."*
>
> Everything Jarvis does from now serves THIS. Every self-walk (§3-14), every research pick, every
> interview-prep deposit — all of it must move one of the five projects below toward "a lab FDE
> would ship this to a paying customer." This file is the scoreboard; AGENTS.md §4 stays the
> detailed state.

---

## 1. The bar — what those people actually do (researched, not guessed)

From OpenAI's FDE postings, Anthropic's Applied-AI FDE posting, and 2026 hiring write-ups:

| Who | What they actually build/do |
|---|---|
| **OpenAI FDE** | Own **discovery → scoping → system design → build → rollout** with customer engineers; write production Python/JS; build **reusable abstractions** that speed up the next engagement; turn customer failures into platform capabilities. Sector variants: healthcare workflows, AI infra (inference perf). |
| **Anthropic FDE (Applied AI)** | Embed with strategic customers; ship **MCP servers, sub-agents, and agent skills that run in production workflows**; hands-on enterprise deployment; work autonomously inside the customer's environment. |
| **AI-engineer hiring signal (2026)** | **Fewer, deeper projects** (2–5, each deployed + documented). The single biggest differentiator: a real **eval suite**. Must show: failure handling, dirty-data handling, RAG with citations + hybrid/rerank, agents with tool-use + planning **boundaries**, cost/latency awareness, "what broke and how I caught it." |

**The bar in one sentence:** a project counts only when a skeptical staff engineer at a customer
could **pull it, verify it, run it, operate it at 3am, and audit its claims** — demo, runbook,
evals, cost model, security answers, CI, all real.

## 2. The "prod-ready" Definition of Done (applies to EVERY project)

A project is DONE only when ALL of these exist and are verified:

1. **Deployed shape** — docker compose (or equivalent) up in one command; smoke script green with zero credentials.
2. **CI green** — deterministic tests gate commits; priced evals gate releases (the two-gate rule).
3. **Eval harness** — golden sets + code-graded metrics + calibrated LLM-judge where needed; eval-gated adoption for every quality lever.
4. **Degrade-not-fail everywhere** — every upstream (LLM/embed/queue/DB) down → named behavior, never a mystery 500.
5. **The embed family** — DEMO (5-min click path), RUNBOOK (3am one-pager), SECURITY (answers citing tests), SLO, cost model, PILOT/renewal evidence.
6. **Observability** — /metrics + ops endpoints + drift/feedback loops; every lever's state observable.
7. **Honesty ledger** — what it does NOT do, written unprompted; every deliberate compromise flagged.
8. **The story** — a rehearsable "walk me through it" narrative anchored to commits, incl. live-caught bugs.

## 3. The five projects

### P-I ✅ (code-done, polish continues) — **Narration-Enrichment: the fintech GenAI platform**
`narration-enrichment/` — transaction intelligence: structured extraction (anti-fabrication
contract), hybrid RAG + contextual retrieval + MMR, knowledge assistant (sufficiency gate,
rolling memory, earned citations), tool-calling, agentic disputes (human gate), semantic cache,
shadow rollout + drift + gap feed, MCP server, insights family. **556 tests, CI green.**
- **Covers the bar:** RAG + citations + hybrid + evals + platform ops — the "deployed service with an eval suite" slot.
- **Remaining to TOP-NOTCH:** Rajat's live legs (P8_DEPLOY checklist), the LLM-judge rungs flipped on with measured evals, a thin UI (the demo deserves a face), load-test numbers (p99 under real RPS).

### P-II 🔲 — **Deep-Research / Multi-Agent Worker** (the Anthropic "sub-agents" shape)
An autonomous multi-agent system that takes a real task end-to-end with durable state:
planner → specialist sub-agents (searcher / reader / synthesizer / critic) → cited report.
Crash-resumable (the trail IS the memory), budgets per agent + lifetime, human gates on
irreversible steps, injection-hardened, full eval harness (task-completion golden set +
calibrated judge). Free-tier friendly (web + free APIs).
- **Why this one:** "agents with planning boundaries" is 2026's #1 asked-for artifact; sub-agents are literally in Anthropic's FDE job description. P6's dispute agent is the single-agent rung — this is the orchestration rung.

### P-III 🔲 — **MCP Integration Hub** (the Anthropic "MCP servers in production workflows" shape)
A production MCP server SUITE over real systems — starting with the ticketing platform
(bookings/payments/notifications as tools + resources) and at least one external system —
with per-key auth + budgets + audit, agent skills packaged on top, and a live Claude-Desktop /
agent-client drill. The narration MCP server (hand-rolled core) graduates to the real SDK
transport here.
- **Why this one:** it's verbatim what Anthropic FDEs ship; and it turns the Java track into GenAI-portfolio surface area (cross-track leverage).

### P-IV 🔲 — **EvalOps: the evaluation + monitoring platform** (the differentiator)
A standalone service the OTHER projects plug into: golden-set registry, run history, code-graded
metrics (recall@k/MRR/exact), calibrated LLM-judge rubrics with divergence tracking, regression
gates wired into CI (release gate, not commit gate), drift + feedback-loop dashboards, cost
telemetry. Narration's eval modules (retrieval_eval, faithfulness, judges, drift, gaps) are the
seed — extracted and generalized into a product.
- **Why this one:** every hiring write-up calls the eval suite "rare and immediately impressive"; making it a PLATFORM (not a script) is the senior separator.

### P-V 🔲 — **Document Intelligence Pipeline** (the enterprise FDE workload)
Dirty real-world documents (scanned statements/invoices/KYC PDFs) → parse/OCR → structured
extraction **with evidence + confidence** (the merchant_evidence discipline at document scale) →
human-review queue for low-confidence rows → downstream analytics. Async pipeline (P4's shape),
per-document custody ladder, review UI. This is the OpenAI-FDE sector-deployment shape
(healthcare/fintech paperwork is where enterprises actually bleed).
- **Why this one:** "handles dirty data end-to-end with a human in the loop" is the FDE war story every interview wants; nothing demos product sense better than a review queue.

## 4. Operating rules under this goal

- **Every §3-14 walk names which project it serves.** Interview-prep deposits (Job B) continue — they are the goal's narration layer, not a separate goal.
- **Depth over breadth:** no sixth project until these five pass §2. Polish on P-I counts as goal work.
- **Order of attack (default, Rajat can reorder):** P-I polish (cheap, mostly done) → P-II (highest market signal) → P-IV (extract while evals are fresh) → P-III → P-V. New arcs get a design paper first (house pattern).
- **The bar's receipts:** [OpenAI FDE posting](https://openai.com/careers/forward-deployed-software-engineer-sf/), [OpenAI FDE (AI infra)](https://openai.com/careers/forward-deployed-engineer-(fde)-ai-infra-sf-san-francisco/), [Anthropic FDE posting](https://www.anthropic.com/careers/jobs/4985877008), [portfolio-signal write-ups](https://dev.to/klement_gunndu/5-ai-portfolio-projects-that-actually-get-you-hired-in-2026-5bpl).

## 5. Scoreboard (update every walk that moves a project)

| Project | Status | §2 DoD items done | Next move |
|---|---|---|---|
| P-I Narration platform | code-done, polishing | 1,2,3,4,5,6,7,8 code-side; live legs open | Rajat's P8_DEPLOY boxes; UI + load numbers |
| P-II Multi-agent worker | **BUILD STARTED (2026-12-04, walks 151–152)** — P0 design freeze (`deep-research/P-II_DESIGN.md`: 10 frozen decisions — context-isolated orchestrator-worker, trail-is-memory, typed bounded plan, 3 budgets, role-scoped tools, double data-framing, earned citations, conflicts-surfaced, EvalOps customer #2, report-boundary human gate) + **P1 trail store + budgets** (own uv project, CAS budget reserves, checkpoint-shaped steps, day-1 CI) + **P2 role-scoped tools + data-framing** (one-door `execute_tool`: menu→args→budget→provider cheapest-first; refused call never reaches a provider, BoomProvider-proven; `frame_untrusted` neutralizes embedded closing markers — frame-escape blocked) + **P3 planner** (existing-rows→budget→LLM order = the budget story; every failure class → deterministic fallback_plan; resume re-entry = zero spend, boom-llm-proven) — **35/35 tests zero-network** + `RESEARCH_LAB.html` notes | 2 (CI), 4 (degrade: tool failures = observations, planner degrades never crashes), 7 (honesty ledger) | P4: sub-agent executor + crash-resume drill |
| P-III MCP hub | seed exists (narration MCP, hand-rolled) | — | design paper; real SDK transport |
| P-IV EvalOps platform | **BUILD STARTED (2026-12-02, Rajat's go)** — P0 design freeze + **P1 core engine SHIPPED** + **P2 dogfood CLOSED (walk 143: narration CI gated ×3 — PII/merchant/retrieval goldens + GitHub Action)** + **P3 IN FLIGHT**; `EVALOPS_LAB.html` notes; **current focus** | 2 (CI two-gate), 3 (evals), 4 (error=result), 7 (honesty) | **P0–P6 ALL SHIPPED + P7 PREPPED (w140–150): engine → dogfood (narration CI gated ×3 + Action) → calibration-gated judges → mining (closed loop) → bootstrap stats → report UI → publish-ready (LICENSE/metadata/`uv build` proven/`PUBLISH.md` runsheet; PyPI name `evalops` taken, `evalops-gate` free); 60 tests, every phase live-drilled** → remaining: the publish itself = Rajat's boxes in `evalops/PUBLISH.md` |
| P-V Doc intelligence | seed exists (P4 async + custody ladder) | — | design paper |

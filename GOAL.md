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
shadow rollout + drift + gap feed, MCP server, insights family. **564 tests, CI green.**
- **Covers the bar:** RAG + citations + hybrid + evals + platform ops — the "deployed service with an eval suite" slot.
- **Remaining to TOP-NOTCH:** Rajat's live legs (P8_DEPLOY checklist), the LLM-judge rungs flipped on with measured evals, ~~a thin UI~~ ✅ walk 195: GET /ui console (static, API-served, textContent-only). ~~load-test numbers~~ ✅ walk 194: eval/run_loadtest.py — measured p50/p99 + Little’s-law saturation evidence (shape, honestly not capacity).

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
| P-I Narration platform | code-done, polishing | 1,2,3,4,5,6,7,8 code-side; live legs open | Rajat's P8_DEPLOY boxes; UI (load numbers ✅ w194) |
| P-II Multi-agent worker | **BUILD STARTED (2026-12-04, walks 151–152)** — P0 design freeze (`deep-research/P-II_DESIGN.md`: 10 frozen decisions — context-isolated orchestrator-worker, trail-is-memory, typed bounded plan, 3 budgets, role-scoped tools, double data-framing, earned citations, conflicts-surfaced, EvalOps customer #2, report-boundary human gate) + **P1 trail store + budgets** (own uv project, CAS budget reserves, checkpoint-shaped steps, day-1 CI) + **P2 role-scoped tools + data-framing** (one-door `execute_tool`: menu→args→budget→provider cheapest-first; refused call never reaches a provider, BoomProvider-proven; `frame_untrusted` neutralizes embedded closing markers — frame-escape blocked) + **P3 planner** (existing-rows→budget→LLM order = the budget story; every failure class → deterministic fallback_plan; resume re-entry = zero spend, boom-llm-proven) + **P4 executor (walk 157, 2026-12-30)** (crash-safe sub-agent loop: checkpoint-then-execute with NULL-observation resume at zero new LLM spend; typed StepAction, finish_task = safe default; **single-writer resume** — CAS `executor_token` claim, duplicate resumer refused at zero spend, explicit `steal` takeover, per-step ownership recheck — the Dec-2026 "checkpoints are not sufficient" gap closed) + **P5 synthesizer (walk 158)** (zero tools, double data-framing, **earned citations**: source-id-in-THIS-run + verbatim-quote verified in CODE, phantom/fabricated/cross-run all dropped+flagged; draft-then-verify crash shape resumes at zero LLM spend) + **P6 critic + EvalOps customer #2 (walk 159)** (verdicts = CODE arithmetic; LLM only detects conflicts, findings verified like citations; "sources disagree" marker never blended; 9 goldens + 2 fail-closed `evalops gate`s live PASS, wired in CI) + **P7 live providers + CLI (walk 160) — CODE-SIDE COMPLETE 🏁** (free DDG-lite→GNews ladder + urllib fetch, certifi TLS; lazy Gemini seam; CLI ask/resume --steal/show/list/check-providers — live drill PROVIDERS GREEN) — **81/81 tests zero-network** (+ w179 RUNBOOK, w183 tool-result clearing, w193 trajectory eval `research grade --gate`) + `RESEARCH_LAB.html` notes | 2 (CI), **3 (evals: golden-gated via EvalOps, fail-closed in CI)**, 4 (degrade everywhere), 7 (honesty ledger), 8 (story: the durable-execution arc) | Rajat: first live `ask` (GEMINI_API_KEY) + judge labels; then P-III design paper |
| P-III MCP hub | **BUILD STARTED (2026-12-30, walk 162)** — P0 design freeze `mcp-hub/P-III_DESIGN.md` (10 frozen decisions: real SDK because the spec now ships on a Mar/Sep cadence; one-hub-N-backends gateway — ticketing/evalops/web behind Protocols with fixtures; read-only v1 with the write rung NAMED; tool-poisoning answered structurally — our static descriptions + frame every backend byte; per-key auth + token-bucket budgets + audit rows = the layer the spec leaves to implementers; stateless core, registry-rendered menus; class-name-only errors; EvalOps customer #3; agent skills shipped ON the hub) + `HUB_LAB.html` + **P1 skeleton SHIPPED (walk 163, 15/15 + live MCPServer boot: governed core SDK-free, one-door dispatch, hashed keys + audit-every-outcome, per-key buckets, day-1 CI; live catch — mcp 2.x FastMCP→MCPServer rename absorbed in the transport layer alone)** + **P2 live ticketing (walk 164: HTTP to the real Java routes, `HUB_BACKENDS=live` flip, `check-backends` drill; honest catch — notifications tool contract changed to match the REAL booking-scoped endpoint)** + **P3 evalops + web live (walk 165, 25/25: LiveEvalOps via uv path-dep library read; LadderWebSearch third per-project copy — live drill 5 hits, first = modelcontextprotocol.io)** + **P4 barrage (walk 166, 30/30: hostile names/args/poisoned results pinned; unknown-name spray = zero bucket spend)** + **P5 EvalOps customer #3 (walk 167: refusal + framing contracts golden-gated, 2× GATE: PASS live, fail-closed in CI)** + **P6 agent skills (walk 168, 33/33: 3 governed-path playbooks as `skill://` resources, static reviewed strings, skills-reference-only-real-tools pinned; Claude-Desktop runsheet in README)** — **P0–P6 CODE-SIDE DONE (+ w180 RUNBOOK.md + w182 `hub audit --summary` silent-failure dashboard, 36/36), [Rajat] = P7 live drills** | 2 (CI), **3 (evals)**, 7 (honesty ledger) | [Rajat] P7: Claude-Desktop drill + live-stack drill |
| P-IV EvalOps platform | **BUILD STARTED (2026-12-02, Rajat's go)** — P0 design freeze + **P1 core engine SHIPPED** + **P2 dogfood CLOSED (walk 143: narration CI gated ×3 — PII/merchant/retrieval goldens + GitHub Action)** + **P3 IN FLIGHT**; `EVALOPS_LAB.html` notes; **current focus** | 2 (CI two-gate), 3 (evals), 4 (error=result), 7 (honesty) | **P0–P6 ALL SHIPPED + P7 PREPPED (w140–150): engine → dogfood (narration CI gated ×3 + Action) → calibration-gated judges → mining (closed loop) → bootstrap stats → report UI → publish-ready (LICENSE/metadata/`uv build` proven/`PUBLISH.md` runsheet; PyPI name `evalops` taken, `evalops-gate` free); 60 tests, every phase live-drilled** → remaining: the publish itself = Rajat's boxes in `evalops/PUBLISH.md` |
| P-V Doc intelligence | **CODE-SIDE COMPLETE 🏁 (walks 169–176, 63/63)** — P0 design freeze + P1 trail store + P2 parse ladder (route recorded, scan-twin honesty) + P3 evidence lie-detector (fabricated-quote drop+cap) + P4 router (floors+rules, named failures) + P5 review loop (correction→golden candidate, escaped report, audit) + P6 **EvalOps customer #4** (2× GATE: PASS live, CI-wired) + P7 live Gemini extractor (lazy SDK, framed document, same one-door lie-detector) + runsheet + **w181 RUNBOOK.md** | design, CI, evals, review-loop, runsheet | **[Rajat] = live drill on a real statement** (doc-intel/README runsheet). **ALL FIVE GOAL PROJECTS NOW CODE-SIDE COMPLETE** |

## 6. DoD audit — all five projects graded against §2 (2026-12-31, walk 178)

Code-side complete ≠ §2-done. The honest grid (✅ verified / 🟡 partial, gap named / 🔲 open):

| §2 item | P-I narration | P-II deep-research | P-III mcp-hub | P-IV evalops | P-V doc-intel |
|---|---|---|---|---|---|
| 1 Deployed shape | ✅ compose+worker+smoke.sh (live-run) | ✅ uv CLI; `check-providers` = keyless smoke (live GREEN) | ✅ serve+keys CLI; boot refuses without key; `check-backends` | ✅ library+CLI; `uv build` proven | ✅ uv CLI; all free verbs runsheeted |
| 2 CI green | ✅ first-run green | ✅ | ✅ | ✅ self-gating | ✅ |
| 3 Eval harness | ✅ EvalOps customer #1 ×3 gates + 4 eval runners + calibrated judge | ✅ customer #2, 2 gates | ✅ customer #3, 2 gates | ✅ it IS the harness, self-gated | ✅ customer #4, 2 gates |
| 4 Degrade-not-fail | ✅ breaker/shed/cache/BM25-resurrection | ✅ fallback_plan, dead-LLM finalize | ✅ DEGRADED-honest drill, class-name errors | ✅ fail-closed everywhere, error=result | ✅ named *_FAILED states, retry-only exits |
| 5 Embed family | ✅ all seven (DEMO/RUNBOOK/SECURITY/SLO/cost/PILOT/postman) | ✅ RUNBOOK (w179) + README+LAB+design | ✅ RUNBOOK (w180) + Claude-Desktop runsheet | ✅ RUNBOOK (w196) + BLUEPRINT + PUBLISH runsheet (tool-shaped — DEMO = the dogfood CIs) | ✅ RUNBOOK (w181) + README runsheet+LAB |
| 6 Observability | ✅ /metrics + 9 ops endpoints + drift×2 + shadow + gaps | 🟡 trail/show/list crash-markers (CLI-shaped; no metrics) | 🟡 audit-every-outcome + CLI audit (no metrics) | ✅ report UI + judge audit trail | 🟡 report HTML + review_reasons (CLI-shaped) |
| 7 Honesty ledger | ✅ | ✅ | ✅ | ✅ | ✅ |
| 8 The story | ✅ P8 capstone narrative | ✅ durable-execution arc | ✅ under-the-SDK arc | ✅ closed-loop arc | ✅ workflow-product arc (FDE S18) |

**Buildable gaps (the polish queue, in order):** ~~(a) mini-RUNBOOKs for P-II/P-III/P-V~~ ✅ shipped walks 179–181 (every check a CLI-verified command; Dec-2026 agent-ops research grounded: session-trace-first, break-glass, executable rows); ~~(b) P-III audit-summary verb~~ ✅ shipped walk 182 (`hub audit --summary`: per-key refusal_rate = the silent-failure dashboard; 36/36). **[Rajat]-only gaps:** every live drill (HOW_TO_RUN + per-project runsheets), P-IV publish, push auth. CLI tools deliberately have no /metrics — a metrics endpoint on a batch CLI would be decoration, not observability (§3-7); their trail tables ARE the observability, said here so it isn't re-litigated.

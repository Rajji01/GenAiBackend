# PITCHES.md — "walk me through your project", rehearsable, all five

Every interview opens here. This file = one 60-second pitch per project + the
cross-questions it invites + where the deep answer lives. **Numbers as of 2026-12-31:
836 tests across six suites, 7 CI workflows green, EvalOps gating 4 dogfood customers.**

## Which project to lead with (by role)

| Role shape | Lead with | Why |
|---|---|---|
| FDE / forward-deployed | **P-I narration** (breadth) or **P-V doc-intel** (product sense) | P-I has the embed family of seven; P-V IS the "review queue = product sense" story (FDE S18) |
| GenAI / agents engineer | **P-II deep-research** | durable execution, budgets-as-code, earned citations — the 2026 agent-ops checklist, shipped |
| Platform / infra | **P-IV EvalOps** | a platform with four real in-repo customers and a closed data loop |
| Integration / tooling | **P-III mcp-hub** | the "spec leaves auth/budgets/audit to the implementer" gap as a product |
| Anything + "how do you operate it" | any + its **RUNBOOK** | every project has a 3am one-pager where each check is a shipped command |

---

## P-I — Narration-enrichment platform (the flagship, 564 tests)

**One-liner:** *"A fintech GenAI platform that treats the LLM as an untrusted component —
and ships the ops story, not just the model calls."*

**60 seconds:** Bank-transaction narrations go in; structured, cited, policy-aware
enrichment comes out. Started as one endpoint, grew into the full platform: RAG with hybrid
retrieval (RRF over dense + BM25), tool-calling chat with a bounded loop, an agentic dispute
workflow with a structurally-enforced human gate, async ingestion on an outbox, multi-model
routing with shadow-mode rollout, drift monitoring both directions, and a semantic cache
with honest invalidation. Everything degrades instead of failing — breaker, shed, BM25
resurrection during embed outages. The part interviewers remember: **nothing the model says
is trusted by construction** — citations are overwritten from ground truth in code, the
dispute agent *cannot* construct an approve action (schema + AST tripwire), PII is redacted
before the model, the embedding, or any log sees a byte.

**Cross-Qs it invites:** "How do you know it works?" → 4 eval runners + calibrated judge +
EvalOps gates in CI (uncalibrated judge CANNOT gate — exit 1). "What breaks at 3am?" →
RUNBOOK rows 1–15, every check an endpoint. "Cost?" → the all-variables-measured formula
(FDE cost model): /ops/llm tokens × cache hit-rate × dedup counters — now including
provider-cache `cached_tokens` per call (w203), deliberately counted but never discounted
in the estimate (rates drift; overcounting is the safe direction for a shout-only budget).
"Why is the reranker OFF?" → the senior beat: it ships behind a flag with its own eval gate
(w200) — 2026 benchmarks show rerankers can raise recall@10 while answer quality drops, so
the flip is a measurement, not a mood. There's also a zero-build static console (`GET /ui`,
w195) for the demo room.

**Deep answers:** `narration-enrichment/` README + P8_DESIGN §8 (the capstone story), FDE.md anchor.

---

## P-II — Deep-research multi-agent worker (81 tests)

**One-liner:** *"Multi-agent research built on the finding that it's ~15× token cost —
so every budget is code, every step is a checkpoint, and every citation is earned."*

**60 seconds:** Orchestrator-worker with context-ISOLATED sub-agents (separate context per
role is both the quality mechanism and the injection bulkhead). The trail is the memory:
every action is checkpointed BEFORE execution, so a crash resumes at zero new LLM spend —
and resume is single-writer (CAS token; takeover is an explicit `--steal`, deliberately not
a time-lease). Three budgets enforced by CAS reserves — a refused call never reaches the
provider. Citations: the model proposes {source_id, quote}; code verifies the source is in
THIS run and the quote is verbatim, or the claim ships flagged `unverified`. Conflicts are
surfaced ("sources disagree"), never blended. Latest polish: tool-result clearing — only
the newest observation rides the prompt full (context rot is real; the trail keeps every byte).

**Cross-Qs:** "Why not parallel agents?" → honesty ledger: sequential by choice, 15× finding.
"What if the LLM returns garbage mid-loop?" → typed StepAction, finish_task is the safe
default — garbage can never become a tool call. "Two resumers race?" → CAS claim, loser
refused at zero spend.

**Deep answers:** `deep-research/P-II_DESIGN.md` (10 frozen decisions), RUNBOOK.md, RESEARCH_LAB.

---

## P-III — MCP integration hub (36 tests)

**One-liner:** *"The MCP spec leaves auth, budgets and audit 'to the implementer' —
this gateway IS that implementer, hardened."*

**60 seconds:** One hub, N backends (a real Java microservice stack over HTTP, EvalOps as a
library, a keyless web-search ladder) behind the official SDK — but the governed core is
SDK-free, which paid off in week one when mcp 2.x renamed FastMCP and the core never felt
it. One-door dispatch, cheapest-first: menu → args → budget → backend, so an unknown-tool
spray burns zero budget tokens. Tool poisoning answered structurally: OUR descriptions are
static, every backend byte is framed. Per-key hashed auth, token-bucket budgets, an audit
row for EVERY outcome including refusals — plus `audit --summary` with per-key refusal rate,
because a gateway can look healthy while refusing half its calls. Read-only v1, write rung
designed-and-deferred.

**Cross-Qs:** "Why does refusal TEXT have eval gates?" → agents parse refusals — drift is
a breaking API change (EvalOps customer #3). "A poisoned page tells the agent to call
delete_everything?" → no such tool exists (read-only), unknown name = audited refusal naming
the real menu. "How would a customer's Claude Desktop use it?" → the runsheet in the README.

**Deep answers:** `mcp-hub/P-III_DESIGN.md`, RUNBOOK.md, HUB_LAB.

---

## P-IV — EvalOps platform (60 tests, 4 dogfood customers)

**One-liner:** *"The eval platform the other four projects actually gate their CIs on —
a closed loop from prod failure to golden to fail-closed gate."*

**60 seconds:** Pure-metrics core (scorers/runner/gate), checksum-versioned datasets,
error-is-a-result. The differentiators: **a judge cannot gate until calibrated** (<30 labels
or <0.85 agreement → exit 1 before any spend); **candidate mining closes the loop** (prod
failures → human promotes → new dataset version, round-trip checksum-proven); paired
bootstrap comparison that says "INSUFFICIENT" under 10 pairs instead of faking a verdict;
a static-HTML report with every DB string escaped (stored-XSS pinned). Proof it's real:
narration, deep-research, mcp-hub and doc-intel all run fail-closed `evalops gate` steps in
their own CIs — four customers, live-drilled, plus a composite GitHub Action.

**Cross-Qs:** "Why fail-closed?" → an eval gate that fails open is decoration. "LLM-as-judge
risks?" → calibration-before-power + divergence logging (the judge's judge). "How does a
floor change ship?" → with its golden, or CI blocks — that's the point.

**Deep answers:** `evalops/P-IV_DESIGN.md`, EVALOPS_LAB, PUBLISH.md (the ship-it runsheet).

---

## P-V — Document intelligence pipeline (63 tests)

**One-liner:** *"Document AI is a workflow product, not a model demo — I sell the system
that knows which extractions to doubt."* (FDE S18)

**60 seconds:** Dirty documents → evidence-first extraction → one human review queue →
analytics. Custody ladder: checksum-idempotent ingest, raw bytes kept (the replay lever),
a named-transition status machine down to DB CHECK constraints. Parse is a LADDER with the
route recorded — a scan fails NAMED (NoTextLayer), never silent-empty. The extractor is a
lie-detector: the model must quote verbatim evidence per field; a fabricated quote is
dropped, capped at 0.5, flagged — and missing evidence is never punished (asymmetric on
purpose: punishing absence teaches always-invent). Router = golden-proven floors + RECOMPUTED
rule-validators into one queue with named reasons. Every human correction mines a golden —
the eval set is built from the customer's own documents during normal review work.

**Cross-Qs:** "Everything lands in review — lower the floor?" → floors are golden-proven;
floor + golden change together or CI blocks. "Why no bounding boxes?" → text-span provenance,
honesty ledger; pixels are a named next rung. "Is 0.9 confidence 90%?" → no — confidence is
not calibrated; that's WHY the floors are eval-gated (EvalOps customer #4).

**Deep answers:** `doc-intel/P-V_DESIGN.md`, RUNBOOK.md, DOCINTEL_LAB, FDE.md S18.

---

## The 10-second version of everything

*"Five production-shaped GenAI systems — a fintech enrichment platform, a multi-agent
research worker, an MCP gateway, an eval platform, and a document-intelligence pipeline —
836 tests, every CI green, each one gated by the eval platform I built alongside them, and
every 'the model is untrusted' claim enforced in code with a test you can read."*

---

## Drill mode — flashcards (walk 192)

**How to use:** cover the answer column, say it OUT LOUD, then check. The answer is the
one-liner you open with; the follow-up detail lives where the pointer says. Pass = you said
the bolded idea without reading. Do a full pass before any interview; re-drill the misses.

### Round 1 — trust & safety (the differentiator round)

| # | Q (interviewer) | Say this (then expand if asked) |
|---|---|---|
| 1 | "LLM hallucinated a citation — how do you stop it?" | **Code, not prompt:** model proposes {source_id, quote}; code checks in-THIS-run id + verbatim quote, else drop + `unverified` flag. Shipped 3× (P-I policy/chat, P-II report). |
| 2 | "Your agent gets prompt-injected — worst case?" | **Blast radius is the design:** read-only whitelist behind one door, budgets by CAS, every move audited. Injected model can only walk its own read-only menu, visibly. |
| 3 | "How can an agent never approve its own dispute?" | **3 layers, 3 failure modes:** schema Literal can't construct approve; invented tool = audited noop; AST tripwire on the loop source. State = structural permission. |
| 4 | "Model's confidence is 0.95 — ship it?" | Self-reported confidence is **untrusted input, not a probability** — flag beats number; floors are golden-proven on OUR corpus (P-V), not assumed. |
| 5 | "Tool poisoning — what is it, your defense?" | Hostile server hides instructions in tool descriptions the client LLM reads. Defense is structural: **our descriptions are static code-reviewed strings**; every backend byte framed. |
| 6 | "PII — when is it redacted?" | **Before everything:** LLM, embedding, cache key, persisted row, logs all see redacted text. And honestly: regex best-effort, Presidio-class DLP is the named next rung. |

### Round 2 — reliability & ops (the 3am round)

| # | Q | Say this |
|---|---|---|
| 7 | "Crash mid-agent-run — what happens?" | **Checkpoint-then-execute:** intention row commits BEFORE the action; NULL observation = crash marker; resume replays the trail at ZERO new LLM spend. |
| 8 | "Two people resume the same crashed run?" | **CAS claim on an executor token** — loser refused at zero spend; takeover is explicit `--steal`, an operator decision, deliberately not a time-lease. |
| 9 | "Gemini is down — what do users see?" | **Degrade, not fail:** breaker opens (microsecond 503 + Retry-After), BM25 resurrects retrieval without embeddings, async jobs park as FAILED/DEAD with a retry lever. |
| 10 | "How do you know a deploy is actually live?" | `/ops/version` — git sha + uptime; "deployed the fix, nothing changed" = fix the ROLLOUT (stale pod), don't debug code that isn't running. |
| 11 | "Retry storm hits — cost?" | **Absorbed before the provider:** idempotent replay serves stored bytes before limiter/breaker; chaos test pins exactly-threshold provider calls. |
| 12 | "A gateway can look healthy while failing everyone — how do you see it?" | **Refusals ≠ errors, counted apart:** `audit --summary` per-key refusal rate (P-III); dashboards split guard-429s from failures (H14) — one mixed line hides every incident. |

### Round 3 — evals (the hiring-differentiator round)

| # | Q | Say this |
|---|---|---|
| 13 | "CI me model mocked hai — CI proves what?" | **The cage, not the animal:** budgets, refusals, framing, state machines. The animal is judged at release by priced evals — two gates, different jobs. |
| 14 | "LLM-as-judge — the risk and your control?" | Judge must **calibrate before it gates**: ≥30 human labels, ≥0.85 agreement, else CANNOT GATE (exit 1, zero spend). Plus divergence logging — the judge's judge. |
| 15 | "Where do eval cases come from after launch?" | **Mining loop:** prod failures → candidate queue → HUMAN decides expected → new checksum version. Prod output is context, never the expected — else you golden your bugs. |
| 16 | "A/B shows 25% drop on 12 cases — rollback?" | Paired bootstrap first: on 12 cases that was honestly **borderline (CI touched 0)**; <10 pairs = INSUFFICIENT, never a faked verdict. Read the movers by name. |
| 17 | "How do you detect quality decay with no labels?" | **The pyramid, free layers always-on:** telemetry → (model, prompt_sha) versions → PSI output-drift + centroid input-drift → shadow → sampled judges. Drift says "moved", eval says direction. |

### Round 4 — architecture judgment (the senior round)

| # | Q | Say this |
|---|---|---|
| 18 | "Why multi-agent at 15× token cost?" | Isolation **buys quality** (separate contexts don't interleave-degrade) AND is the injection bulkhead. Where it's not worth it, I didn't: P4 ingestion is a deliberate non-agent. |
| 19 | "Why is your MCP core SDK-free?" | Moving-target dependency (Mar/Sep spec cadence) earns an **anti-corruption layer** — proven day one: mcp 2.x renamed FastMCP, one file changed, core never felt it. |
| 20 | "Semantic cache — the hard part?" | **Invalidation:** TTL + policy-version bust + prompt-sha bust + ops kill-switch. A false hit is a silently wrong answer; over-invalidation is the cheap side. |
| 21 | "Agent drifts after 30 steps — why?" | **Context rot.** Tool-result clearing: newest observation full, old = excerpt + trail-pointer marker. Window = cache; the trail (DB) = disk. |
| 22 | "Scanned PDF, no text layer?" | **Named failure (NoTextLayer), never silent-empty** — silent empty poisons downstream and looks like a model problem. OCR is a designed seam with a trigger, not built. |
| 23 | "What would you build differently?" | Honesty ledgers exist per project — e.g. P-II sequential-by-choice, P-V no bounding boxes, in-process limiter state — each with its **named trigger** to upgrade, so it's a decision, not debt. |

**Scoring note (self-audit):** a miss = you read the answer OR said the mechanism without the
why. 23/23 twice in a row = drill retired to weekly. Misses feed the next study session.

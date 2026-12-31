# PITCHES.md — "walk me through your project", rehearsable, all five

Every interview opens here. This file = one 60-second pitch per project + the
cross-questions it invites + where the deep answer lives. **Numbers as of 2026-12-31:
824 tests across six suites, 7 CI workflows green, EvalOps gating 4 dogfood customers.**

## Which project to lead with (by role)

| Role shape | Lead with | Why |
|---|---|---|
| FDE / forward-deployed | **P-I narration** (breadth) or **P-V doc-intel** (product sense) | P-I has the embed family of seven; P-V IS the "review queue = product sense" story (FDE S18) |
| GenAI / agents engineer | **P-II deep-research** | durable execution, budgets-as-code, earned citations — the 2026 agent-ops checklist, shipped |
| Platform / infra | **P-IV EvalOps** | a platform with four real in-repo customers and a closed data loop |
| Integration / tooling | **P-III mcp-hub** | the "spec leaves auth/budgets/audit to the implementer" gap as a product |
| Anything + "how do you operate it" | any + its **RUNBOOK** | every project has a 3am one-pager where each check is a shipped command |

---

## P-I — Narration-enrichment platform (the flagship, 556 tests)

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
(FDE cost model): /ops/llm tokens × cache hit-rate × dedup counters.

**Deep answers:** `narration-enrichment/` README + P8_DESIGN §8 (the capstone story), FDE.md anchor.

---

## P-II — Deep-research multi-agent worker (77 tests)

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
824 tests, every CI green, each one gated by the eval platform I built alongside them, and
every 'the model is untrusted' claim enforced in code with a test you can read."*

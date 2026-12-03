# P-II_DESIGN.md — Deep-Research Multi-Agent Worker: Phase 0 design freeze

> **GOAL project:** P-II (GOAL.md §3). The Anthropic-FDE "sub-agents in production" shape:
> planner → specialist sub-agents (searcher / reader / synthesizer / critic) → **cited report**,
> crash-resumable, budgeted, injection-hardened, eval-gated.
>
> **Walk 151 (2026-12-04).** House pattern: a new arc starts with a design paper. This file is
> the freeze — later walks implement it phase by phase and may amend it only with a dated note.

---

## 1. Why this project, and why NOW

- 2026's #1 asked-for portfolio artifact is "agents with **planning boundaries**" (GOAL §1);
  sub-agents are verbatim in Anthropic's FDE job description.
- P6 (dispute agent) is the single-agent rung already shipped: checkpoint-then-execute, dual
  budgets, structural human gate, safe-default action. **P-II is the orchestration rung** —
  the same discipline, one level up, where the agents are the untrusted components of each other.
- EvalOps (P-IV) just shipped. P-II is designed from day 1 as **EvalOps customer #2** — its
  task-completion golden set and calibrated judge run through `evalops gate` in CI. The
  platform products feed each other; that's the portfolio story.

**Research input (2026-12-04, secondary write-ups of Anthropic's multi-agent research system
+ production-pattern guides):** orchestrator-worker is THE production pattern; the measured
win (≈90% over single-agent on research evals) comes at **≈15× token cost**, and the mechanism
that pays is **separate context windows per subagent** — not parallelism, not orchestrator
cleverness. Production failure modes named across sources: cost blowups, over-privileged
tools, synthesis that silently blends conflicting findings, evals that grade the path instead
of the outcome, missing human checkpoints.

Every one of those five failure modes has a frozen decision below.

## 2. What it is (one paragraph)

A CLI-driven worker: `research run "question"` creates a durable **run**; a planner LLM call
produces a **typed, bounded plan** (N specialist tasks); each task executes as an isolated
sub-agent with ONLY its brief and role-scoped tools; findings land in the trail as rows; a
synthesizer composes a report whose **citations are earned in code**; a critic pass checks the
report against the trail and surfaces conflicts; the run can crash at ANY row and resume.
Free-tier friendly: all LLM/search/fetch boundaries are injectable seams; the test suite
needs zero network, zero keys.

## 3. Frozen decisions (the ten)

1. **Orchestrator-worker, context-isolated.** One planner + typed worker tasks. A sub-agent
   sees ONLY: its role prompt + its task brief + its OWN tool observations. Never the user's
   full conversation, never another agent's raw context. **Context isolation is the product
   mechanism** (the research finding), and it is also the injection bulkhead: a poisoned page
   can poison at most one task's context.

2. **The trail IS the memory.** Tables: `research_runs`, `plan_tasks`, `agent_steps`,
   `sources`, `reports`. Every step row is written **before** its action executes
   (checkpoint-then-execute, P6). Crash-resume = re-read rows and continue from the first
   incomplete task; no in-memory-only state anywhere. SQLite via SQLAlchemy, env-swappable to
   Postgres (EvalOps decision reused verbatim).

3. **The plan is a typed artifact, never free text.** Planner output = Pydantic-validated
   `Plan` (extra="forbid"): 1..MAX_TASKS tasks, each `{role, brief, step_budget}`. Role from a
   closed enum. A garbled/unvalidatable plan does NOT crash and does NOT free-text its way
   through: **safe default = a single-task fallback plan** (one searcher task on the raw
   question) — the P6 "garbled step can never accidentally propose" rule, applied to planning.

4. **Three budgets, all enforced in code.** (a) per-task step budget (plan-declared, clamped
   to a ceiling), (b) run-lifetime LLM-call budget (CAS `reserve_llm_call`, refuses BEFORE
   provider spend — P6's mechanism lifted), (c) source-fetch budget per run. Exhaustion is
   never an error: it forces **finalize-with-what-exists**. The 15× cost finding is why
   budgets are decision #4 and not an appendix.

5. **Least-privilege tool registry per ROLE.** searcher: `web_search` + `fetch_url`; reader:
   `fetch_url` only; synthesizer and critic: **NO tools** — they read only trail rows handed
   to them by code. One door (`execute_tool`, P5's registry shape): unknown tool → audited
   observation naming the role's real menu; args validated by per-tool Pydantic models.

6. **Everything fetched is DATA; so is every sub-agent's report.** Two framing boundaries:
   (a) fetched page content is data-framed before it enters a sub-agent prompt (page
   injection can't instruct its own reader); (b) a sub-agent's finding is data-framed before
   it enters the synthesizer prompt (**cross-agent injection**: a compromised searcher must
   not be able to instruct the synthesizer). The orchestrator trusts code-validated
   structures, never agent prose.

7. **Citations are earned at the report level.** The synthesizer may CLAIM `[source:N]`; code
   then verifies N exists in this run's `sources` table, and any verbatim quote is actually
   in the stored fetched text (the walk-10/136 phantom-quote lie-detector at report scale).
   Failed verification → citation dropped + logged + the claim flagged `unverified` in the
   report. The LLM can never smuggle a fabricated source past the code (P2/P3 invariant).

8. **Conflicts are surfaced, never blended.** The critic receives the draft + per-task
   findings (data-framed) and returns typed verdicts per claim: supported / unsupported /
   **conflicting** (sources disagree). Conflicting claims ship in the report UNDER a
   "sources disagree" marker with both citations — the synthesis-error failure mode answered
   structurally. The critic's arithmetic (counts, coverage) is computed in code, judge-style.

9. **Every boundary is a seam; EvalOps gates the output.** `llm` per role via a
   `model_for(role)` router (P7's shape); `SearchProvider` / `FetchProvider` protocols with
   fixture implementations for tests (zero network, zero keys — the suite is the P8
   zero-secret CI dividend again). Golden set = research tasks with code-checkable report
   properties (must-cite source X, must-surface the planted conflict, must-refuse-fabricated
   citation); gated by `evalops gate` in CI. Judge-graded quality comes ONLY after a
   calibration run (EvalOps' own product rule, eaten as its customer).

10. **Read-only blast radius; the human gate is the REPORT boundary.** v1 sub-agents can only
    search and fetch — nothing irreversible exists to gate mid-run. The structural human
    checkpoint is: the worker never POSTS/sends/publishes its report anywhere; it writes rows
    and files, a human decides what leaves. If a future walk adds an acting tool, it inherits
    the P6 three-layer gate (schema can't construct the action / invented tool = audited
    noop / AST tripwire). Named now so it isn't improvised later.

## 4. Data model (v1)

| Table | Row = | Key columns |
|---|---|---|
| `research_runs` | one question end-to-end | id, question, status CHECK(planning/running/finalizing/done/failed), llm_calls_used, llm_call_budget, fetches_used, fetch_budget, created_at, finished_at |
| `plan_tasks` | one planned sub-agent task | id, run_id FK, task_index, role CHECK(searcher/reader), brief, step_budget, status CHECK(pending/running/done/failed), (run_id, task_index) UNIQUE |
| `agent_steps` | one checkpointed step | id, task_id FK, step_index, action_json (intention, written BEFORE execution), observation_json (nullable until executed), created_at, (task_id, step_index) UNIQUE |
| `sources` | one fetched/stored source | id, run_id FK, url, title, content (stored text), fetched_by_task FK, checksum, created_at |
| `reports` | one synthesized report version | id, run_id FK, draft_json (claims + citations), verified_json (post-verification), critic_json (verdicts), created_at |

Status columns are the locks (ingest_jobs pattern); claim-by-CAS where concurrent workers
could race (single-process v1, but the column shape doesn't change later — walk-16 lesson).

## 5. Phases

| Phase | Ships | Done when |
|---|---|---|
| **P0** | this freeze + LAB + scaffolding | this walk |
| **P1** | `db.py` + `schemas.py` + budgets (CAS reserve, clamps) | budget refusal test-proven BEFORE any fake spend |
| **P2** | tool registry + role scoping + data-framing helpers + fixture providers | hostile page/unknown tool tests green, zero network |
| **P3** | planner: typed Plan, bounded, fallback-plan safe default | garbled-plan test lands on the 1-task fallback |
| **P4** | sub-agent executor: checkpoint-then-execute loop + crash-RESUME | kill-mid-task test resumes from rows, no re-spend on done steps |
| **P5** | synthesizer + earned citations (source-id + verbatim-quote verification) | fabricated-citation test: dropped + flagged, never shipped as real |
| **P6** | critic + conflict surfacing + **EvalOps golden set + CI gate** | planted-conflict golden passes via `evalops gate` |
| **P7** | CLI polish (`research run/resume/show/report`) + README/RUNBOOK/DEMO slice | smoke script green with zero credentials |

Live legs (real search API, real LLM quota, judge calibration labels) = [Rajat]'s, collected
in a P-II runsheet at P7 (P8_DEPLOY pattern).

## 6. Honesty ledger (what v1 deliberately is NOT)

- **Not parallel.** Tasks run sequentially in one process. The trail schema supports parallel
  claim-by-CAS later; building a process pool before the loop is correct would be §3-7 theater.
- **Not a browser.** `fetch_url` is text-over-HTTP with a size cap; no JS rendering, no PDFs
  (P-V's territory). A page that needs rendering is an honest `fetch_failed` observation.
- **Not self-improving.** No reflection loops beyond the single critic pass; "more than 10
  subagents for complex research" (Anthropic's rule) is a later rung — MAX_TASKS starts small.
- **No live search key in CI, ever.** Fixtures in tests; the live `SearchProvider` impl is a
  config choice at deploy time.

## 7. Interview Qs this design banks (6)

1. Why does a multi-agent system beat a single agent on research — and what does it cost?
   (separate context windows; ≈15× tokens; budgets as the design answer)
2. How do you stop a prompt-injected web page from steering your whole system? (context
   isolation = bulkhead; double data-framing; code-validated structures between agents)
3. What does "crash-resumable" mean mechanically? (checkpoint-then-execute; trail rows;
   resume = re-read, done steps never re-spend)
4. How do you make an agent's citations trustworthy? (earned in code: source-id existence +
   verbatim-quote check; unverified flagged, never silently shipped)
5. Your synthesizer merges two sources that disagree — what should happen? (conflict
   surfaced as a typed verdict with both citations, never blended; critic arithmetic in code)
6. How do you eval an agent system without flaky CI? (outcome-graded goldens with
   code-checkable properties, fixture providers, zero network; judge only after calibration —
   the two-gate rule)

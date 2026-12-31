# Deep-Research Multi-Agent Worker (P-II)

> planner → specialist sub-agents (searcher / reader) → trail → synthesizer → critic →
> **cited report**. Crash-resumable (the trail IS the memory), triple-budgeted,
> injection-hardened, eval-gated by EvalOps. The Anthropic-FDE "sub-agents in production" shape.

| Read | What |
|---|---|
| `P-II_DESIGN.md` | Phase 0 design freeze: the 10 frozen decisions, data model, phases P0–P7 |
| `RESEARCH_LAB.html` | **Build notes per walk** — Hinglish cards, diagrams, tables, interview Qs |

## Status

**CODE-SIDE COMPLETE 🏁** — P0–P7 shipped (walks 151–160), **81/81 tests zero-network,
zero keys**; EvalOps customer #2 (2 fail-closed gates in CI); live drill
`check-providers` → PROVIDERS GREEN. Trajectory eval: `uv run research grade --gate` (walk 193 — FREE, grades every stored trail). On-call page: **`RUNBOOK.md`** (walk 179 — every
check is a shipped command). [Rajat]'s leg: first live `ask` with GEMINI_API_KEY.

## Quickstart

```bash
cd deep-research
uv sync
uv run pytest -q                   # 81 passed, zero network
uv run research check-providers    # FREE live drill -> PROVIDERS GREEN
```

## Build log

- **Walk 151 (2026-12-04)** — Phase 0 design freeze: `P-II_DESIGN.md` (10 frozen decisions —
  context-isolated orchestrator-worker, trail-is-the-memory, typed bounded plan with a
  safe-default fallback, 3 code-enforced budgets, least-privilege per role, double
  data-framing, earned citations at report level, conflicts surfaced never blended, every
  boundary a seam + EvalOps customer #2, read-only blast radius with the human gate at the
  report boundary) + data model (5 tables) + phases + honesty ledger + 6 interview Qs.
  Research input: Anthropic multi-agent write-ups — the ≈90%-win/≈15×-cost finding and
  separate-context-windows mechanism are decisions #4 and #1 respectively.
- **Walk 152 (2026-12-04)** — Phase 1 trail store + budgets SHIPPED (own uv project):
  `db.py` (5 tables; `agent_steps.observation_json` nullable = the checkpoint-then-execute
  resume marker; `save_source` idempotent by content checksum per run; `RESEARCH_DATABASE_URL`
  env-swap + StaticPool in-memory fix pre-applied) · `schemas.py` (typed `Plan`/`PlanTask`,
  extra=forbid; budgets CLAMP — 999 steps → 6, 12 tasks → first 5 — while invented
  roles/fields/empty plans reject → `fallback_plan()` = 1 searcher task on the raw question;
  over-ambition and garbage are different failure classes) · `budgets.py` (CAS reserve:
  one atomic UPDATE whose WHERE is the budget check; commits immediately — a reservation
  that isn't durable isn't a checkpoint; counter can never exceed budget, test-pinned) ·
  CLI stub · `ci-deep-research.yml` (locked sync + tests, zero secrets). **17/17 tests
  first-run green, zero network.**
- **Walk 153 (2026-12-04)** — Phase 2 role-scoped tools + data-framing SHIPPED: `tools.py` —
  `web_search` + `fetch_url` behind ONE door (`execute_tool`): role menu (reader gets
  fetch_url only; refusal names the role's REAL menu for self-correction) → Pydantic args
  (extra=forbid) → **fetch budget CAS BEFORE the provider** (resolve-before-spend,
  BoomProvider-proven: a refused call never reaches a provider) → provider (failure = class
  name ONLY — provider error messages are untrusted bytes, "internal-host" leak test-pinned
  absent). `frame_untrusted()` wraps every fetched page/snippet as DATA and **neutralizes
  embedded closing markers** — a hostile page carrying our own closing tag cannot break out
  of its frame (walk-149's stored-XSS escape, prompt edition). Fetched pages land as
  checksum-deduped `sources` rows (truncated-with-flag past 20k chars). Fixture providers =
  the zero-network test/golden seam. **27/27 green (10 new).**
- **Walk 154 (2026-12-04)** — Phase 3 planner SHIPPED: `planner.py` — `plan_run()` with the
  order-is-the-budget-story pipeline: existing rows FIRST (resume = zero LLM spend,
  boom-llm-proven) → budget CAS SECOND (refused = fallback, zero spend) → LLM call LAST.
  Every failure class (prose/junk JSON, schema violation, empty tasks, provider explosion)
  lands on the SAME deterministic `fallback_plan()` — one searcher task on the RAW question,
  nothing invented, no second LLM call inside the fallback. Over-ambitious plans clamp into
  rows (12 tasks → 5, step_budget 99 → 6). Re-planning on resume deliberately impossible:
  it would burn budget AND orphan the old tasks' trail. **35/35 green (8 new, first-run).**
- **Walk 157 (2026-12-30)** — Phase 4 executor SHIPPED: `executor.py` — the sub-agent loop,
  built against the Dec-2026 durable-execution consensus ("checkpoints are necessary but not
  sufficient"). Per task: typed `StepAction` with **finish_task as the safe DEFAULT** (garbled
  LLM output can never become a tool call), **checkpoint-then-execute** (action row durable
  before anything acts; `observation_json IS NULL` = the crash marker resume re-executes with
  ZERO new LLM spend), prompt rebuilt from PERSISTED steps each iteration (the trail IS the
  memory). **Single-writer resume (the research-named gap):** `claim_run` CAS-claims an
  `executor_token`; a duplicate resumer is refused with zero spend; takeover is an explicit
  `steal=True` (operator decision — deliberately NOT a time-lease: no clock skew, no timeout
  guessing); every step rechecks ownership, so a stolen-from executor stops within one step
  (test-pinned). Step budget forces an end; LLM-budget exhaustion finalizes gracefully.
  **47/47 green (12 new, first-run — crash-resume, duplicate-resume and steal drills included).**
- **Walk 158 (2026-12-30)** — Phase 5 synthesizer SHIPPED: `synthesizer.py` — the most
  injection-exposed stage gets three structural defenses: **zero tools** (no ROLE_TOOLS entry —
  a hijacked synthesizer has nothing to call), **double data-framing** (every source enters the
  prompt via `frame_untrusted`; hostile closing-tag escape test-pinned), and **earned
  citations** — the LLM proposes `{source_id, quote}`, CODE verifies: id exists IN THIS RUN
  (cross-run = fabricated — provenance is the product) + quote VERBATIM in the stored content;
  failures drop + log, a claim with no survivors ships `unverified: true` (walk-10's
  phantom-quote lie-detector, report edition). Crash shape = budget shape: draft committed
  first (priced), verification second (pure code) — a crash between them resumes at ZERO new
  LLM spend. No sources → deterministic no-evidence report without touching the LLM.
  **59/59 green (12 new, first-run).**
- **Walk 159 (2026-12-30)** — Phase 6 critic + EvalOps customer #2 SHIPPED: `critic.py` —
  the labor split IS the design: supported/unsupported is CODE (citation arithmetic — no model
  vote), the LLM's only unique job is conflict DETECTION, and even its findings are proposals:
  both sides need verbatim quotes from DIFFERENT in-run sources (same pure check citations go
  through) or the finding drops + logs. Verified conflicts ship under a "sources disagree"
  marker with both citations — never blended. Degrade shape: scan failures (budget/dead
  LLM/garbage/<2 sources) record a reason while verdicts still ship — the code half is never
  hostage to the model half; the run closes (`done` + finished_at). **EvalOps customer #2
  live:** `eval/evalops/` bridge imports the PURE verify functions (runs in the evalops venv,
  never touches the DB layer) + 9 goldens (fabricated/phantom/mixed/planted-conflict/
  same-source) + 2 fail-closed gates — **both live-drilled locally: GATE: PASS** — wired into
  CI, which now also watches `evalops/**`. **66/66 green (7 new, first-run).**
- **Walk 160 (2026-12-30)** — Phase 7 live providers + CLI: **P-II code-side COMPLETE 🏁**.
  `live_providers.py` (lead-enrichment's proven free stack, deliberate per-project copy: DDG
  lite → Google News RSS ladder, urllib + stdlib HTML→text, certifi TLS everywhere) +
  `llm.py` (free Gemini seam, LAZY import — zero-network paths never pay the SDK) + the real
  CLI: `ask` (priced, budget-clamped end-to-end), `resume --steal` (crashed run's token is
  still claimed — takeover is an operator decision), `show`/`list` (FREE trail/report reads;
  crash markers visible as "NOT EXECUTED"), `check-providers` (FREE live drill, no LLM —
  **live-run: 5 real hits + example.com fetch → PROVIDERS GREEN**). **74/74 green (8 new).**
  Remaining legs = Rajat's: first live `ask` with GEMINI_API_KEY; judge-graded quality labels.
- **Walk 179 (2026-12-31)** — **`RUNBOOK.md`**: the 3am one-pager (GOAL §6 DoD item-5 gap
  closed). 10 symptom→check→action rows where every check is a shipped command; grounded in
  Dec-2026 agent-ops research: session-trace-first (the trail IS the record — `show` is step
  1), silent-runaway triage (row 7: CAS budgets make the undetected-loop class structurally
  impossible), break-glass takeover (`resume --steal` = the operator lever, no time-lease by
  design), plus the "will NOT do" ghost-hunting killer. README status block un-staled same
  walk (was frozen at P3/35 tests).
- **Walk 183 (2026-12-31)** — **tool-result clearing** (Anthropic context-engineering,
  structural edition; 77/77, 3 new first-run). The rebuilt executor prompt carried every
  step's FULL observation — 6 × 20k chars = the "context rot" surface (recall degrades as
  the window fills). Now only the newest executed observation rides full; older ones are
  cleared to a 400-char excerpt + an honest marker naming total size and where the full
  text lives. **Prompt view only** — the trail tables keep every byte (test-pinned:
  cleared-from-prompt + stored-in-full in the same assertion), so resume/replay semantics
  are untouched. The agent's own `note` field remains the running summary.

- **Walk 193 (2027-01-01)** — **trajectory eval** (`trajectory.py` + `research grade`;
  81/81, 4 new first-run). The Anthropic agent-eval framing (run + record every step +
  grade + aggregate; code/model/human graders) applied to the trail we already keep:
  pure code-graders, zero LLM/network, so EVERY stored run is graded. **Regression
  checks GATE** (`--gate` exits 1): budgets respected, checkpoint discipline (NULL
  observation on a DONE run = decided-but-never-executed), per-task step budgets, clean
  finish. **Capability metrics REPORT only** (citation yield, unverified rate, source
  utilization, step efficiency) — no baseline, no threshold; None-never-fake-0.0 when a
  run has no report. Model-graded rubric deliberately not built (faithfulness-judge
  territory, priced + calibration-gated).

## Run it

```bash
cd deep-research
uv sync && uv run pytest -q        # 81 passed, zero network
uv run research check-providers    # FREE live drill -> PROVIDERS GREEN
uv run research ask "why did the 2024 CrowdStrike outage spread so fast?"   # needs GEMINI_API_KEY
uv run research list               # FREE
uv run research show 1             # FREE - trail, sources, cited report
uv run research grade --gate       # FREE - trajectory eval over every stored trail
uv run research resume 1 --steal   # pick up a crashed run (explicit takeover)
```
Key sourcing: env `GEMINI_API_KEY`, or `deep-research/.env`, or `../narration-enrichment/.env`.

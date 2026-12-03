# Deep-Research Multi-Agent Worker (P-II)

> planner → specialist sub-agents (searcher / reader) → trail → synthesizer → critic →
> **cited report**. Crash-resumable (the trail IS the memory), triple-budgeted,
> injection-hardened, eval-gated by EvalOps. The Anthropic-FDE "sub-agents in production" shape.

| Read | What |
|---|---|
| `P-II_DESIGN.md` | Phase 0 design freeze: the 10 frozen decisions, data model, phases P0–P7 |
| `RESEARCH_LAB.html` | **Build notes per walk** — Hinglish cards, diagrams, tables, interview Qs |

## Status

P0 (design freeze) + P1 (trail store + budgets) + P2 (role-scoped tools + data-framing) +
P3 (planner) shipped — walks 151–154, 2026-12-04.
The suite is **zero network, zero keys** by design (every LLM/search/fetch boundary is an
injectable seam); live legs are [Rajat]'s, collected in a runsheet at P7.

## Quickstart

```bash
cd deep-research
uv sync
uv run pytest -q     # 35 passed, zero network
uv run research      # CLI stub (real surface lands at P7)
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

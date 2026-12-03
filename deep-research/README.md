# Deep-Research Multi-Agent Worker (P-II)

> planner → specialist sub-agents (searcher / reader) → trail → synthesizer → critic →
> **cited report**. Crash-resumable (the trail IS the memory), triple-budgeted,
> injection-hardened, eval-gated by EvalOps. The Anthropic-FDE "sub-agents in production" shape.

| Read | What |
|---|---|
| `P-II_DESIGN.md` | Phase 0 design freeze: the 10 frozen decisions, data model, phases P0–P7 |
| `RESEARCH_LAB.html` | **Build notes per walk** — Hinglish cards, diagrams, tables, interview Qs |

## Status

Phase 0 (design freeze) shipped — walk 151, 2026-12-04. Implementation starts at P1
(trail store + budgets). The test suite will need **zero network, zero keys** by design
(every LLM/search/fetch boundary is an injectable seam); live legs are [Rajat]'s, collected
in a runsheet at P7.

## Build log

- **Walk 151 (2026-12-04)** — Phase 0 design freeze: `P-II_DESIGN.md` (10 frozen decisions —
  context-isolated orchestrator-worker, trail-is-the-memory, typed bounded plan with a
  safe-default fallback, 3 code-enforced budgets, least-privilege per role, double
  data-framing, earned citations at report level, conflicts surfaced never blended, every
  boundary a seam + EvalOps customer #2, read-only blast radius with the human gate at the
  report boundary) + data model (5 tables) + phases + honesty ledger + 6 interview Qs.
  Research input: Anthropic multi-agent write-ups — the ≈90%-win/≈15×-cost finding and
  separate-context-windows mechanism are decisions #4 and #1 respectively.

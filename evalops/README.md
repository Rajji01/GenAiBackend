# EvalOps (P-IV) — evals that gate releases

> *"Langfuse watches, Braintrust experiments — EvalOps GATES."*

The eval platform that closes the loop: production failures become eval cases, judges are
calibrated before they grade, and releases are **blocked by evidence** — `evalops gate`,
fail-closed, exit 1 in CI.

| Read | What |
|---|---|
| `BLUEPRINT.md` | Market research, competitors, the five wedges, phases P0–P7 |
| `EVALOPS_BLUEPRINT.html` | The visual pitch (4 diagrams) — open in a browser |
| `P-IV_DESIGN.md` | Phase 0 design freeze: data model, gate semantics, CLI contract |
| `EVALOPS_LAB.html` | **Build notes per walk** — easy cards, flow diagrams, tables, interview Qs |

## Quickstart (zero LLM calls, zero credentials)

```bash
cd evalops
uv sync
uv run pytest -q                          # 17 passed
uv run evalops run examples/smoke_dataset.json --task examples/demo_task.py:classify
uv run evalops gate --config examples/gate.json   # exit 0 = release allowed
uv run evalops history
```

## Build log

- **Walk 140 (2026-12-02)** — Phase 0 design freeze (`P-IV_DESIGN.md`): 8 frozen decisions
  (pure metrics core, checksum-versioned datasets, error-is-a-result, fail-closed gate,
  provenance from day 1, SQLite→Postgres via env, module:function task seam, LAB notes
  discipline).
- **Walk 141 (2026-12-02)** — Phase 1 core engine SHIPPED: `metrics.py` (stdlib-only scorers:
  exact/contains/icontains/regex) · `schemas.py` (extra=forbid dataset contracts, dup-key
  validation) · `db.py` (4 tables, StaticPool in-memory fix pre-applied) · `datasets.py`
  (checksum-idempotent registry, edits bump version) · `runner.py` (exploding case = result
  row, errored stays in every denominator, min_score None-never-fake-0.0) · `gate.py`
  (fail-closed: unknown metric FAILs, errored case breaches even without a floor, per-case
  floor catches what the mean hides) · `cli.py` (register/run/gate/history, gate speaks exit
  codes). **17/17 tests green first run; CLI live-drilled** — passing gate exit 0, typo'd
  metric → "GATE: FAIL (release blocked)" exit 1, history shows 3 runs all on dataset v1
  (checksum idempotency observed live).

## What it deliberately does not do yet

No UI, no LLM judges (Phase 3 — calibration first), no OTel ingest/candidate mining (Phase 4),
no pairwise/bootstrap stats (Phase 5), no server/auth (library-first). Each has a named phase,
not a vague "later".

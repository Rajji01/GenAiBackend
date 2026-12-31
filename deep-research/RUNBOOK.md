# RUNBOOK — deep-research (the 3am one-pager)

**Who reads this:** whoever is holding the pager when a research run "looks wrong".
**Ground rule (Dec-2026 agent-ops consensus):** the first action in an agent incident is
pulling the complete session record — here that record already exists: the trail tables
ARE the memory, so `show` is step 1, not log-grepping. Every check below is a copy-paste
command; every lever is named. This file lives in git next to the code it describes.

All commands run from `deep-research/`.

## First 3 minutes

```bash
uv run research list                 # 1. which runs exist, which are open
uv run research show <run_id>        # 2. THE session record: plan, steps, budgets, crash markers
uv run research check-providers      # 3. FREE live drill: search ladder + fetch reachable?
```

Read `show` top-down: a step with a **NULL observation is the crash marker** — the action
was checkpointed, execution never finished. That is a resume point, not data loss.

## Symptom → check → action

| # | Symptom | Check (shipped) | Action |
|---|---|---|---|
| 1 | Run stuck / process died mid-run | `show <id>` — NULL-observation step present? | `uv run research resume <id>` — re-executes through the one door at ZERO new LLM spend (checkpoint-then-execute). |
| 2 | `resume` refused: "run is claimed" | Another executor holds `executor_token` (single-writer CAS) | If you are SURE the old executor is dead: `resume <id> --steal`. **This is the break-glass lever** — an operator decision by design (no time-lease: no clock skew, no timeout guess). A stolen executor stops within one step. |
| 3 | Report claims carry `unverified: true` | That claim's citations failed CODE verification (source-id not in THIS run, or quote not verbatim) | Working as designed — treat those claims as ungrounded. Don't re-run hoping for better luck; fix the question or the sources. |
| 4 | Report says "sources disagree" | Conflict findings verified with quotes from two different sources | By design: conflicts are surfaced, never blended. Read both citations; the disagreement IS the finding. |
| 5 | Report empty / "no evidence" | `check-providers` — DDG lite + GNews ladder + fetch green? | Provider block/challenge page → the ladder already walked down; if ALL rungs red it's network/TLS (certifi is wired in; verification is never turned off). |
| 6 | Run ended early, tasks unfinished | `show <id>` — budgets block: llm_calls / fetches / steps used vs budget | Budget exhaustion finalizes gracefully BY DESIGN. Start a new run with higher budgets (they clamp at schema maxima; 999 → 6 is the clamp working, not a bug). |
| 7 | "Is it in a runaway loop burning quota?" | `show <id>` budgets block | Structurally impossible to exceed: every LLM call and fetch passes a CAS reserve BEFORE the provider is touched. The 11-days-undetected runaway class cannot happen here — the budget is code, not a prompt instruction. |
| 8 | Plan looks dumb (1 generic search task) | `show <id>` — plan block | That is `fallback_plan`: the LLM reply was junk/refused/over-budget, and every failure class degrades to the SAME deterministic 1-task plan. Check GEMINI_API_KEY / provider health, then start a fresh run. Resume NEVER re-plans (structurally). |
| 9 | CI gate FAIL (`evalops gate`) | Gate output names the failing golden case | A citation/conflict contract drifted. Fix the code, or consciously change the golden WITH the change that justifies it — never loosen a threshold to get green. |
| 10 | Provider error text looks useless ("TimeoutError") | — | Deliberate: provider messages are untrusted bytes; only the exception CLASS NAME is recorded. The class name + which rung failed is the diagnosis. |

## What this system will NOT do (don't hunt ghosts)

- **No parallel sub-agents** — tasks run sequentially (honesty ledger; "multi-agent ≈ 15× tokens" was the design input).
- **It is not a browser** — no JS rendering; a JS-only page honestly yields thin text.
- **No live key in CI** — the suite is zero-network; gates run on fixtures.
- **Resume never re-plans and never spends on the LLM for already-executed steps.**
- **Steal is never automatic.** If two executors ever fight, a human chose that; the per-step ownership recheck bounds the damage to one step.

## Escalation packet

`show <id>` output + the budgets block + `check-providers` output + the gate name if CI is red.
That is the complete session record — there is nothing else to collect.

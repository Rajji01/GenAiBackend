# Pilot report — proving value with numbers the platform already measures (§3-14 walk 80)

The pilot ends in 4 weeks and someone asks: *"did it work?"* If that question is answered with
opinions, the renewal is a negotiation; if with numbers, it's a formality. This page is the FDE
move: **agree the success criteria on day 1, and make every criterion a number a shipped
endpoint already reports.** (The embed family's seventh page: demo sells, runbook runs, cost
model bills, runsheet ships, SLO signs, security clears — **this one renews.**)

## 1. Day-1 agreement (before any traffic)

Write down, with the customer, per criterion: the METRIC, the SOURCE endpoint, the TARGET, and
who reads it weekly. A criterion without a shipped source gets renegotiated into one that has
it — *during the pilot is too late to start measuring.*

## 2. The four value stories and their shipped sources

| Story | Metric | Source (shipped) |
|---|---|---|
| **It works** | enrichments processed, mean confidence, failure classes | `/stats` (volume, avg confidence), `/ops/ingest` (DONE vs DEAD, reasons) |
| **It's accurate — on THEIR data** | eval pass-rate on a customer golden set | `eval_runs` history (`GET /eval/history`), built from ~20 of THEIR transactions labeled in week 1 |
| **It's cheap** | cost per 1k narrations + the levers' savings | `/ops/llm` (tokens, est. cost), `/ops/cache` (hit-rate = calls not paid for), batch `deduped` + idempotent-replay counters |
| **It's operable** | incidents paged vs self-healed; time-to-answer "what happened?" | RUNBOOK drill log, `/metrics` guard states, correlation-id traces, DLQ/DEAD counts (zero silent loss — S2) |

## 3. Week-1 tasks that make week-4 possible

1. **Label the golden set** (~20 customer transactions) — turns "seems right" into a
   pass-rate; week 4 reruns the SAME set (`run_eval.py`) so the number is comparable.
2. **Snapshot the baseline**: what did this cost them BEFORE (manual categorization
   time/rate)? Value = delta, and the "before" number is unrecoverable later.
3. **Stamp the deploy** (`GIT_SHA` → `/ops/version`) so every number in the report is tied to
   a build.

## 4. The honest section (what a pilot CANNOT prove)

- **Scale**: pilot volume ≠ production volume; what transfers is the ARCHITECTURE's headroom
  (the admission ladder, the async split) — show the H16/H18 ladders, don't extrapolate a
  curve from 4 weeks.
- **Accuracy on unlabeled traffic**: the golden set is a sample; the faithfulness judge is
  calibrated, not omniscient. Offer the eval-gated release process (SLO.md's quality clause),
  not a blanket accuracy claim.
- **Rare-event ops**: a 4-week pilot likely sees zero provider outages; point at the chaos
  tests + breaker design rather than claiming "it never went down" (it was 4 weeks).

## 5. The renewal one-liner

*"Here's the day-1 sheet we both signed, here's each number from your own instance's
endpoints, here's the eval on your own data — and here's the list of what four weeks can't
prove, with the design evidence for each."*

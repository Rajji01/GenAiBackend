# RUNBOOK — EvalOps (P-IV): "the gate failed / the judge refused" one-pager

**Audience:** whoever owns a CI pipeline that runs `evalops gate` (that includes the four
in-repo customers: narration, deep-research, mcp-hub, doc-intel). Every check below is a
shipped command — nothing here asks you to read source. House rule: the gate is
**fail-closed by design** — most "incidents" on this page are the gate doing its job.

## First 3 minutes

```bash
cd evalops
uv run evalops history                      # what ran, when, pass rates
uv run evalops report --out report.html     # one HTML: datasets / runs / calibrations / candidates
uv run evalops candidates list              # is the mining queue piling up?
```

In a customer repo, the failing step's log already names the gate config — open that JSON
first; the thresholds in it are the contract that just fired.

## Symptom → check → action

| # | Symptom | Check (shipped) | Action |
|---|---|---|---|
| 1 | CI red on `evalops gate` (exit 1) | step log prints per-threshold results; `history` shows the run | This is the product working. Read WHICH threshold breached. A `per_case_floor` breach names the case — fix the regression, or if the behavior is newly correct, change the golden **in the same PR** (floor change without its golden = CI blocks, by design). |
| 2 | Gate red but "nothing changed" | `git log` on the dataset JSON + the task file; `history` for the last green run | Datasets are checksum-versioned — a byte change IS a new version. Diff the golden file and the task bridge; the gate resolves the file it is pointed at, so a silent edit cannot hide. |
| 3 | `CANNOT GATE` from a judge (exit 1, zero spend) | `evalops judge list` — labels count + agreement | Not an outage: <30 labels or <0.85 agreement = the judge has not earned gating power. Add human labels and `judge calibrate` again. Do NOT lower the floor to ship. |
| 4 | Judge calibration "lost" after a DB move | `judge list` on the DB the gate uses (`EVALOPS_DATABASE_URL`) | Latest-wins lives in the DB: a fresh/other DB has no calibration → judge gates nothing (fail-closed). Recalibrate against the DB CI actually uses. |
| 5 | `json.loads` dies on a config/dataset | file was written by PowerShell? | BOM. All three JSON reads are `utf-8-sig` since walk 146 — if you still see it, the file is double-encoded; rewrite it UTF-8 (no BOM). |
| 6 | `compare` says INSUFFICIENT | pairs count in the output | <10 shared cases = no honest verdict exists. Add cases; never read the point estimate anyway. |
| 7 | `compare` refuses two runs | dataset VERSION of each run in `history` | Paired comparison demands the same dataset version — re-run the older side on the current version. Cross-version "comparison" would be fiction. |
| 8 | Candidates piling up, auto-approve flat | `candidates list` + report's candidates panel | The loop is dead at the HUMAN step, not in code. Review and `promote`/`reject` — rejected rows stay stored (evidence). Then `export` writes the new golden version to the file the gate reads. |
| 9 | Report shows empty panels | the named empty states in report.html | Honest empties ("no calibrations yet - judges cannot gate") are states, not bugs. An empty panel after months of runs = you are pointed at the wrong DB (check `EVALOPS_DATABASE_URL`). |
| 10 | Gate green but prod regressed | `candidates add` the prod failure | The golden set has a coverage gap — that is exactly what mining is for: failure → candidate → human decides expected → new version → the gate learns. Prod output is context, never the expected. |

## What this platform will NOT do (read before ghost-hunting)

- **It never fails open.** A misconfigured gate, a missing dataset, an uncalibrated judge —
  all exit 1. If CI passed, the gate genuinely held.
- **It never invents a verdict.** <10 pairs = INSUFFICIENT; degenerate label distributions =
  kappa None; no calibration = CANNOT GATE. Absence of evidence is reported as absence.
- **It never auto-promotes a mined case.** A human decides the expected value, always.
- **It never calls a model itself.** Judges and tasks are YOUR callables behind the seam —
  EvalOps imports no provider SDK; a quota bill from an eval run belongs to the task/judge.
- **Scoring is free for all; GATING is earned** — calibration before power, thresholds
  proven on goldens.

## Escalation packet

`report.html` + the failing gate config JSON + `history` output + (for judge issues)
`judge list`. That is the whole story — the DB rows are the audit trail.

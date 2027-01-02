# RUNBOOK — lead-enrichment (the batch CLI's 3am page)

One page for the person whose enrichment run "didn't work." This is a BATCH CLI, not a
service — there is no pager; the failure shape is "the CSV came back wrong/empty" and every
check below is a shipped command or a column in the output file. (Embed-family rule: every
project ships its own one of these — walks 179/180/196 for the service-shaped siblings.)

## First 3 minutes

1. `uv run leads --check-providers` — the FREE live drill. GREEN = search ladder + fetch +
   TLS are fine; the problem is downstream (LLM/quota/CSV). Not green = stop here, the
   table below has the provider rows.
2. Open the output CSV — read the `Status` column before anything else. Every row carries
   its own verdict: `Enriched` / `Error: <ClassName>` / degrade flags. **A failed run does
   not exist; failed ROWS do** — per-row isolation is the design.
3. Re-run the same command. Idempotent by design: `Enriched` rows are SKIPPED (zero spend),
   only failed rows retry. Re-running is always safe and is usually the fix for transient
   provider wobble.

## Symptom → check → action

| # | Symptom | Check | Action |
|---|---|---|---|
| 1 | Search returns 0 hits, NO error | This is the known challenge-block shape — html.duckduckgo serves a challenge page as a 200 (caught live, 2026-12-20) | Nothing to fix: the LADDER is the fix (DDG lite → Google News RSS walks down on empty OR error). If BOTH rungs are empty, the company may genuinely have no footprint — that's data, not an outage |
| 2 | `CERTIFICATE_VERIFY_FAILED` on fetch | Windows' lazy intermediate-cert store (caught live) | Already defused: all TLS goes through a certifi `SSLContext`. If it reappears, `uv sync` (certifi updates ride the lock). NEVER turn verification off — not a lever this project has |
| 3 | `Error: ResourceExhausted` / 429-shaped class in Status | Gemini free tier ≈ 5 req/min | Re-run with `--limit 1`-sized bites, or wait a minute and re-run — Enriched rows skip, so the retry only pays for the failures |
| 4 | Rows stuck `Error: ValidationError` | Model output failed the Pydantic schema for that lead | Re-run (often transient). Persistent on one lead = its page text is pathological; check the fetched site manually — the row's error class names the layer |
| 5 | `recent_news` looks thin / a URL you expected is missing | The anti-fabrication guard: a model-invented URL that the search NEVER returned is DROPPED in code + the row flagged (walk-136 pattern) | Working as designed — the `sources` column is code-earned from real provider results; thin sources = thin real coverage, not a bug |
| 6 | Whole run dies before any row | Missing `GEMINI_API_KEY` (env/.env) or malformed input CSV header | `--check-providers` needs NO key — use it to split "providers vs key" in one command. Input CSV must carry the sample's exact headers |
| 7 | Website text looks empty for a JS-heavy site | Honest limit: stdlib fetch, **no JS rendering** (flagged in README) | Expected degrade — the LLM still scores on search-ladder news. The upgrade (headless browser) is a named non-goal at free tier |
| 8 | Same lead enriched twice / double spend suspected | `Status` column — `Enriched` rows skip on re-run; spend is 1 search + 1 fetch + 1 LLM call per lead, BY CODE (test-pinned counting provider) | If the counter test is green, double spend is structurally impossible per run; across runs, skipping is keyed on the Status column — don't blank it between runs |

## What this tool will NOT do (ghost-hunting killer)

- **No agent loop** — the budget is CODE (deterministic pipeline), not a prompt instruction;
  it cannot "decide" to call a provider twice.
- **No JS rendering, no paid APIs** — every leg is keyless/free except the one Gemini call.
- **No silent row loss** — every input row reaches the output CSV with a Status verdict.
- **No fabricated sources** — `sources` is code-earned; model-invented URLs are dropped+flagged.

## Escalation packet

The output CSV (Status column IS the incident report) + the `--check-providers` output +
the exact command line. Tests: `cd lead-enrichment && uv run pytest` (32, zero network).

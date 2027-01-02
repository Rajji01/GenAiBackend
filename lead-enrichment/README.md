# lead-enrichment — Sales & Lead Enrichment, free-tier rebuild

A rebuild of the freeCodeCamp "AI Agents for Beginners" sales-lead-enrichment
agent (YouTube: youtu.be/5tigibIvyFo) with **every paid dependency replaced**:

| Reference (paid) | This rebuild (free) |
|---|---|
| Oxylabs Web API `/v1/search` | A free **search ladder**: DuckDuckGo lite endpoint → Google News RSS (both keyless; DDG is unofficial and may challenge-block — live-caught — so empty/error walks down to RSS) |
| Oxylabs Web API `/v1/scrape` (JS rendering) | `urllib` GET + stdlib HTML→text (**no JS rendering** — a JS-only SPA yields thin text; pipeline leans on search snippets) |
| OpenAI GPT-4.1 | free-tier Gemini, structured output validated by Pydantic |
| Google Sheets trigger + writeback | a local CSV (same columns), idempotent re-runs |
| n8n agent loop + prompt-begged budget ("call EXACTLY ONCE") | a deterministic pipeline — the budget is **code**: 1 search + 1 fetch + 1 LLM call per lead, extra spend structurally impossible |

What a lead gets: ICP fit score (1–10), tier (Hot / Warm / Cold-Disqualify),
qualification reason, company summary, recent news (**no fabricated URLs — a
URL the pipeline never saw gets dropped by code and the row flagged**),
3 talking points, an outreach subject + sub-120-word email, and a `sources`
column **earned by code** (only URLs actually searched up or fetched).

> **Something off with a run?** → [`RUNBOOK.md`](RUNBOOK.md) — the 3-minute triage
> (Status column first, `--check-providers` drill, symptom table, what this tool will NOT do).

## Run it

```bash
cd lead-enrichment
uv sync
uv run pytest -q                 # zero network, zero keys

# FREE live wiring check (no LLM): DDG search + fetch
uv run leads --check-providers

# One lead (needs GEMINI_API_KEY in env or a nearby .env)
uv run leads --company Linear --website https://linear.app --contact "Sarah Chen" --role "VP of Operations"

# Batch: reads the sheet-shaped CSV, writes sample_leads.enriched.csv
uv run leads --csv sample_leads.csv --limit 1
```

`GEMINI_API_KEY` is read from the environment, `lead-enrichment/.env`, or
`../narration-enrichment/.env` (the repo's gitignored key home). Free-tier
quota is ~5 req/min — `--limit 1` is the reference's own "test one row" tip.

## Design notes (the interesting bits)

- **Agent loop deliberately NOT used.** The reference runs GPT-4.1 tool-calling
  and then begs it in the prompt to call each tool exactly once. This workflow
  has no branching that needs judgment (always: search → fetch → score), so it
  is a pipeline; the LLM is spent only on the judgment step. 3+ LLM calls → 1.
- **Degrade-not-fail:** dead search / unreachable site / JS-only page each add
  an honest flag (`search_failed:X`, `fetch_failed:X`, `page_truncated`,
  `no_evidence`) and the run continues with the remaining evidence. Flags ride
  into the CSV `status` column — a degraded enrichment says so.
- **Untrusted web content is data-framed** before entering the prompt, with
  embedded closing-marker neutralization (a hostile page can't close its own
  frame and start issuing instructions).
- **Per-row isolation:** one lead's failure marks that row `Error: <Class>`
  (class name only) and the batch continues; rows already `Enriched` are
  skipped on re-run.

- **Two live catches shipped as fixes (2026-12-20):** (1) `html.duckduckgo.com`
  anomaly-blocked this client while `lite.duckduckgo.com` answered → lite is
  the default AND Google News RSS rides below it as a markup-stable fallback
  (an RSS feed is a published format, not scraped HTML). (2) Windows' lazy
  intermediate-cert store failed stdlib TLS verification on valid sites →
  every `urlopen` uses a certifi-backed `SSLContext` — verification is never
  turned off.

Notes + interview Qs: `LEAD_LAB.html`. Tests: 32, zero network.
Live drill: `uv run leads --check-providers` → PROVIDERS GREEN (2026-12-20).


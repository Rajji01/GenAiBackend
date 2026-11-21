# SLO sheet — what we sign, what we measure it with (§3-14 walk 66)

The customer's procurement asks: *"what SLA do you commit to?"* This sheet is the FDE answer:
every number below is measurable **from surfaces already shipped in this repo** — nothing here
needs new instrumentation to be audited. (The embed quartet's fifth page: demo sells it,
runbook runs it, cost model bills it, runsheet ships it — **this page signs it.**)

## 1. The SLIs — defined before any target (the definition IS the negotiation)

| SLI | Definition | Measured from (shipped) |
|---|---|---|
| **Availability (sync)** | non-5xx responses ÷ all responses, **per surface class** | access logs + correlation IDs; `/metrics` guard states explain dips |
| **Refusal rate** | guard 429/503-with-`Retry-After` ÷ all responses — **counted separately, never as errors** | H14's refusals-vs-failures split; limiter/shed/breaker counters |
| **Latency** | p99 per surface class (never mean — p99 lives in the retry paths) | histogram buckets (ticketing twin shipped); narration via access logs |
| **Async durability** | accepted (202) jobs that reach DONE or an *explained* terminal state (FAILED/DEAD with reason) | `/ops/ingest` (DEAD count, oldest-QUEUED age), `jobs/{id}` |
| **Freshness (async)** | time from 202 → DONE, p95 | `ingest_jobs` timestamps |

**The load-bearing clause:** a 429 or breaker-503 with `Retry-After` is the platform **working as
designed** (admission control), not an outage. It gets its own budget line (refusal rate), not a
place inside the availability SLI. Signing one mixed "error rate" number means every flash crowd
eats your availability budget while users were being correctly sequenced.

## 2. The targets (per surface class — one number for everything is malpractice)

| Surface class | Availability | p99 latency | Notes |
|---|---|---|---|
| **Free reads** (`/stats`, `/insights/*`, `/ops/*`, `/metrics`) | 99.9% monthly | 300 ms | Zero external deps — DB-only; this is the class readiness (`/health/ready`) gates |
| **Priced sync** (`/enrich`, `/chat`) | 99.5% monthly | 15 s | Sits on a third-party model — see §4 pass-through |
| **Async intake** (`/policies/ingest-async`) | 99.9% on the **202** | 1 s (the 202) | "202 means committed row" — durability ≥ 99.99% of accepted jobs reach a terminal state with a reason; **zero silent loss** (S2's ladder of custody) |
| **MCP** (`/mcp` work methods) | 99.5% | 500 ms | Read-only SELECTs behind auth + token bucket |

## 3. Error-budget math (what 99.5% actually buys)

99.5% monthly = **~3.6 hours** of failed-request budget; 99.9% = ~43 minutes. Budget burn is
watched on the dashboard, not discovered at month-end. **Budget policy (the senior clause):**
when a class has burned >50% of its monthly budget, feature flips pause (Card-8 levers stay
where they are), and the remaining budget is spent on recovery work only. An exhausted budget
is a *process* trigger, not a penalty negotiation.

## 4. The pass-through honesty (what we will NOT sign)

- **We don't out-promise our supplier.** The priced paths sit on a third-party LLM; the SLA we
  sign is bounded by the SLA we buy. Mitigations are real and shipped — breaker (fast-fail, not
  hang), fallback model chain (`model_router`), semantic cache + idempotent replay (both answer
  with zero provider involvement) — but a total multi-region provider outage degrades priced
  paths to refusals. The contract says "degrade," and the *refusal* SLI stays measurable.
- **No accuracy SLA.** Enrichment correctness is probabilistic; it gets an **eval-gated quality
  process** (golden sets, faithfulness judge, calibration-before-gating, release gates), not an
  uptime-shaped number. Quality commitments are "evals run per release, thresholds fail-closed,
  reports shared" — process SLAs, honestly keepable.
- **Free-tier footnote (this deployment):** on Gemini free tier the hard quota (5 rpm) is the
  real ceiling; production SLOs above assume a paid tier. The valve (429 at intake) is what
  makes the quota visible instead of silently queue-bloating.

## 5. The one-liner for the room

*"Per-surface SLOs, refusals budgeted separately from failures, async signed on durability not
speed, no number we can't measure from the endpoints you already have, and no promise our model
supplier doesn't make to us."*

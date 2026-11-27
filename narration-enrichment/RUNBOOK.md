# RUNBOOK.md — the customer on-call one-pager

**Who this is for:** the CUSTOMER's on-call engineer at 3am (the FDE hand-off artifact —
`interview-prep/FDE.md`), and anyone operating this platform. Every check below is an endpoint or a
log line that **already exists** — nothing here is aspirational.

**The contract this platform makes:** it *degrades, it does not die*. A broken embed never turns a
200 into a 500; a dead provider answers in microseconds (circuit open), not after a 20s timeout; a
full queue refuses honestly (429 + Retry-After). So most "outages" here are the platform *telling
you* which upstream is sick — the runbook's job is to route you to the right dashboard fast.

---

## First 5 minutes (always the same)

1. `GET /health` → is the process even up? (No auth. Checks NOTHING downstream — that's liveness.)
2. `GET /health/ready` → can it do WORK? One real DB probe; `503 {"db":"unreachable"}` = the DB is
   the incident, stop blaming the app. (The LLM provider is deliberately NOT here — a provider blip
   degrades per-request via the breaker; it must not evict instances.)
3. `GET /ops/version` (auth) → `git_sha` + `started_at` + `uptime_seconds` — **is the build you
   think you shipped actually running?** `git_sha: "unknown"` = the deploy skipped the stamp;
   a days-old `started_at` after a "successful" rollout = pipeline green, pod old.
4. `GET /stats` → request volume sane? rate-limit headroom left?
5. `GET /ops/llm` (auth) → per-surface calls / `provider_down` / `error` counts, p50/p95 latency,
   **token budget line** — this one screen usually names the sick layer.
6. Grep the logs for the correlation id from the failing client request (`X-Correlation-Id` comes
   back on every response; all log lines carry it). One id = one request's whole story.

*(Order matters: alive → ready → which build → how busy → which upstream → which request. Each
step rules out a whole class before you pay for the next.)*

---

## Symptom → check → action

| # | Symptom (what the client sees) | Check (what already exists) | Action |
|---|---|---|---|
| 1 | `503` "circuit open" on /enrich or /chat | `/ops/llm` → `provider_down` rising; log `enrich_circuit_open` | The LLM provider is down and the breaker is protecting you: **do nothing** — it self-probes (HALF_OPEN) and heals on the first success. Sustained >15min: check the provider's status page; set `FALLBACK_MODEL` (P7 chain) if a second vendor key exists. |
| 2 | `429` + Retry-After on /enrich | `/stats` → `rate_limit_remaining_*` at 0 | The shared provider quota is spent. Clients must honor Retry-After. Do NOT raise `ENRICH_RATE_LIMIT_*` without real provider headroom — the limiter mirrors Gemini's own caps. |
| 3 | `503` "load shed" (microsecond-fast) | log `enrich_load_shed`; `/ops/llm` p95 climbing | The in-flight cap (8) is protecting latency. Brief spike: clients retry after 1s and it clears. Sustained: find WHY requests are slow (usually #1's provider latency) before touching the cap — raising it under a slow upstream melts the box (metastable overload). |
| 4 | Async ingest "stuck", jobs QUEUED forever | `/ops/ingest` → `queue_depth`, `oldest_queued_age_seconds`, per-status counts | Worker running? (`python -m narration_enrichment.worker`). The sweep re-sends stale QUEUED and re-arms FAILED automatically. `DEAD` > 0 = poison docs: read each job's `error` via `GET /jobs/{id}` — that's a document problem, not a pipeline problem. Once the cause is fixed, `POST /jobs/{id}/retry` un-parks it (fresh attempts budget, no DB surgery). |
| 5 | Bill / token spend spiking | `/ops/llm` → `budget.exceeded=true`, which surface's tokens | Identify the surface (enrich? chat? judge?). Check `/ops/cache` hit-rate — a cache gone cold multiplies spend. The budget SHOUTS, never blocks (by design) — the human decides. |
| 6 | Enrichment quality drifting / repeated narrations costing money | `/ops/cache` → `hit_rate`, `enabled` | Hit-rate near 0 with repetitive traffic = investigate (threshold 0.985 is deliberately strict; embed outage also forces misses — see `rag_embed_failed` logs). First check `enabled` — someone may have flipped the kill-switch. **Cache serving stale/wrong answers? `SEMANTIC_CACHE_ENABLED=false` + restart = no-deploy OFF** (every request takes the normal LLM path). |
| 7 | Customer's agent (MCP) suddenly rate-limited | log `mcp_rate_limited key=<prefix>` | That key exceeded burst 20 / 1-per-sec sustained — almost always a tool-calling loop bug on THEIR side. The key prefix identifies the client; the refusal carries the exact retry-after. The bucket protects everyone else — no action needed server-side. |
| 8 | "Is it safe to deploy?" | `uv run pytest` (~460, no network) + the eval gates: `eval/run_eval.py`, `run_eval_disputes.py`, `run_eval_retrieval.py` (free lexical mode), `run_eval_faithfulness.py` (quota) | Any gate exiting non-zero = **do not deploy**; the per-case output names the exact query/case that regressed. Gates are fail-closed on purpose. |
| 9 | "Did customer PII reach the model/store?" | log `pii_redacted kinds=[...]` (KINDS only, never values); `tests/test_pii.py` | No — redaction runs before the LLM, embeddings, cache key, DB row, and logs. If a new PII shape leaked through: add the pattern to `pii.py` (ordered specific-before-greedy), add the test, and treat it as an incident (best-effort regex is NOT a DLP — escalate per the data-processing agreement). |
| 10 | Replayed/doubled client requests | response header `X-Idempotent-Replay: true` | Working as designed: a client retry with the same `Idempotency-Key` + body replays the stored 200 (one LLM spend). A 422 "key reused with different body" is a CLIENT bug — tell them. |
| 11 | "We deployed the fix but behavior didn't change" | `GET /ops/version` → `git_sha` + `uptime_seconds` | If the sha is old or uptime predates the rollout, the deploy never landed (or hit a stale replica) — fix the ROLLOUT, don't debug code that isn't running. `git_sha:"unknown"` = relaunch with the stamp: `GIT_SHA=$(git rev-parse --short HEAD) docker compose up` (P8_DEPLOY Phase 1). |
| 12 | "Can we switch to the candidate model yet?" / shadow errors rising | `/ops/shadow` (auth) → `agreement_rate`, `avg_confidence_delta` (signed: shadow − primary), `errors`, last-5 disagreements | Don't flip on a vibe — the agreement number IS the decision input (walk 121). `agreement_rate: null` = not enough sampled runs yet (raise `SHADOW_SAMPLE_PERCENT` / wait for the daily cap to accumulate, `SHADOW_DAILY_CAP`=10). `errors` rising = the CANDIDATE is sick, users unaffected by design (shadow never serves, never raises). Read the disagreement sample before any flip; the flip itself is one env edit (`ENRICH_MODEL`) + the rollback is the same edit backwards. |
| 13 | Category mix looks weird / "model feels different lately" | `/ops/drift` (auth) → `psi`, `verdict`, `psi_contribution` (blame-sorted) | `verdict: null` = thin windows (<20 rows) — insufficient evidence, NOT "stable"; do nothing. `moderate` (PSI ≥ 0.1): correlate with changepoints — `/ops/llm` `prompt_versions`/model per surface (did WE change something?), provider status (did THEY?). `major` (≥ 0.25): top `psi_contribution` category names the mover; run the golden eval (`eval/run_eval.py`) for direction — drift says "moved", never "worse" (walk 123). **Which SIDE moved?** `/ops/drift/input` (walk 133) watches the INPUTS (narration-embedding centroid vs the baseline's own day-to-day wobble, z-scored): input `major` + output stable = upstream data changed; output `major` + input stable = the MODEL changed (check `/ops/llm` versions / provider). `z_score: null` with a distance = baseline can't self-calibrate (zero variance) — not drift. |
| 14 | Retrieval quality dipped after an embed outage / cache stays cold on repeat traffic | logs `rag_embedding_failed` during the outage window; rows with `embedding=NULL` | During an embed outage new rows save WITHOUT embeddings (by design — the user's answer never waits on storage). BM25 still finds them; the dense channel and the semantic cache never will — until repaired. **Lever: `POST /ops/backfill-embeddings?limit=N`** (auth; SPENDS embed quota, clamped ≤50/run) — run it in bites AFTER the provider heals; `stopped_on_error` non-null = still sick, stop pulling. `remaining` in the response is the progress bar (walk 128). |
| 15 | Assistant keeps saying "I don't have that information" / users report unanswered questions | `GET /ops/gaps` (auth) → `verdict_counts` (the rate) + `gaps` (the questions, newest first) | Each gap row IS a backlog item: the question users asked that the corpus couldn't ground (walk-134 verdict weak/empty, persisted walk 138). Fix = add/extend the policy doc that answers it and re-ingest — the verdict flips to `grounded` on its own. A weak-rate JUMP right after a policy ingest = coverage/chunking regression (check what changed). `unknown` in the counts = embed outages (row 14's problem), deliberately never listed as gaps — operational noise is not a coverage hole. |

---

## What this platform will NOT do (so you don't hunt for ghosts)

- It never blocks on the cost budget (shouts only), never auto-approves a dispute (the human gate is
  structural — the agent has no code path to `mark_approved`), and never lets an LLM invent a
  citation (ground-truth overwrite in code).
- Shadow mode never serves the candidate's answer to a user, never touches the breaker, and never
  fails a request (post-response, swallowed errors, own daily cap) — a "shadow incident" is a
  dashboard observation, not an outage. Drift never pages on thin data (`verdict: null` ≠ stable).
- In-process state (rate windows, breaker, shed counter, cache stats, MCP buckets) resets on
  restart and is per-process — a multi-replica deploy moves these to Redis first (known limit).
- SQLite is the store at this scale; the Postgres/pgvector migration is the named P7-AWS leg.

**Escalation:** anything not matching a row above → collect the correlation id, the `/ops/llm` +
`/ops/ingest` screens, and the last 50 log lines, then escalate to the platform team (the FDE).

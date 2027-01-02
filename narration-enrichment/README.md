# Narration Enrichment

Turns a messy bank transaction narration into structured, validated JSON —
using an LLM, but never trusting it blindly.

```
"UPI/P2M/509912345678/PAYTM/SWIGGY BANGALORE/Payment"
        │
        ▼
{
  "merchant": "Swiggy",
  "category": "food_delivery",
  "transaction_type": "UPI",
  "confidence": 0.95
}
```

## Problem

Bank statement narrations are inconsistent, provider-specific strings —
nobody hands you clean sentences. Asking an LLM to "extract this as JSON"
and parsing the response with `json.loads()` looks fine until it isn't:
the model wraps its answer in a ` ```json ` fence, or returns
`"confidence": "High"` instead of a number, or invents a completely
different shape. All three of these are things this project actually
reproduced against a real model, not hypotheticals (see Day 2 below).

The fix isn't a smarter prompt — it's validating untrusted output at the
boundary, the same way you'd validate untrusted user input.

## Architecture

```
Client
  │  POST /enrich {"narration": "..."}
  ▼
FastAPI (main.py)
  │  EnrichRequest (Pydantic) — rejects bad input before the LLM is ever called
  ▼
service.py
  │  Instructor-wrapped Gemini client, response_model=TransactionEnrichment
  ▼
Gemini (gemini-3.6-flash)
  │  forced through the schema via native function-calling (Mode.TOOLS),
  │  not by hoping the model writes correct JSON prose
  ▼
TransactionEnrichment (Pydantic) — validated, typed, or a clean 422/504/500
```

Config (model name, timeout, retries, API key) lives in `config.py`,
read once from the environment — nothing is hardcoded in the request path.

## Setup

```bash
uv sync
cp .env.example .env   # then put your real GEMINI_API_KEY in .env
```

Get a free Gemini API key at https://aistudio.google.com (no credit card
needed).

## Run

```bash
uv run uvicorn narration_enrichment.main:app --reload
```

Then either:
- open http://127.0.0.1:8000/docs for interactive Swagger UI, or
- `curl -X POST http://127.0.0.1:8000/enrich -H "Content-Type: application/json" -d '{"narration":"UPI/P2M/509912345678/PAYTM/SWIGGY BANGALORE/Payment"}'`

## Test

```bash
uv run pytest -v
```

**564 tests** (measured 2027-01-02), no network calls, no API key required — the
LLM and the embedding calls are both mocked out for every test that goes through
the HTTP layer, and the database is swapped for an in-memory SQLite instance.
`tests/conftest.py` sets a placeholder `GEMINI_API_KEY` so the suite runs
on a fresh clone with no `.env` file (the key is never sent anywhere), and
defaults `SEMANTIC_CACHE_ENABLED=false` — the suite's constant mock embedding
vectors would false-hit the semantic cache (any two texts look identical);
`tests/test_semantic_cache.py` re-enables it and owns its vectors.

## The console — `GET /ui` (walk 195, FREE)

Boot the API and open <http://127.0.0.1:8000/ui> — a single static page served BY
the API (zero CORS, zero build, zero new deps): health dot + build sha, a try-enrichment
box (PRICED badge; the retry button demonstrates the idempotent replay with its
`X-Idempotent-Replay` header), stats, insights digest, `/ops/cache`+`/ops/llm`, and the
quality watch (drift / input drift / shadow / gaps). The page holds no data, so it is
open; authed panels send your `X-API-Key` per request (sessionStorage — tab-scoped).
Rendering is textContent-only — DB strings are hostile input (walk 149), and the test
pins the discipline by usage shape (`.innerHTML`), not by word — walk 104’s
mention-vs-use lesson caught itself live while writing it.

## Reranker — the precision rung, ships OFF (walk 200)

`RETRIEVAL_RERANK=true` adds ONE listwise LLM call that re-orders the final top-k
(`reranker.py`): the model proposes an id order, the CODE validates it — invented ids
dropped+logged, forgotten candidates appended in original order (a reranker reorders,
never loses). Breaker-gated both ways (open circuit = zero spend) and degrade-not-fail
(any failure keeps the fused order). OFF by default for two measured reasons: it adds a
full LLM round-trip per retrieval (real prod rerankers are <100ms cross-encoders), and
2026 benchmarks show reranking can raise recall@10 while answer quality falls. The gate:

```bash
uv run python eval/run_eval_retrieval.py --channels all --rerank   # quota: 1 embed + 1 rerank call per case
```

Flip only if the hybrid_rr row wins AND the target path can afford the latency.

## Provider-cache telemetry — `cached_tokens` (walk 203)

Gemini's IMPLICIT prompt caching reports `cached_content_token_count` even on the free
tier — the platform was throwing it away. Every enrich call's `llm_calls` row now records
`cached_tokens` (additive nullable column, `_ensure_column` #7 — old rows honestly NULL)
and `GET /ops/llm` rolls it up per surface: "of today's 400 prompt tokens, 250 came from
the provider's cache." Deliberate: `est_cost_usd` does NOT apply the cached discount —
provider cache rates drift (and doubled on 2027-01-01), and for a shout-only budget
overcounting is the safe direction. The count is the fact; the discount math belongs to
the operator and today's rate card. Concept notes: `anthropic-course/concepts/25_prompt_caching.md`
(Claude `cache_control` vs Gemini context caching, fleet lens).

## Load shape — measured p50/p95/p99 (walk 194, FREE)

```bash
# shell 1: boot with a placeholder key (nothing priced is called)
GEMINI_API_KEY=placeholder uv run uvicorn narration_enrichment.main:app --port 8002
# shell 2: hammer the free surfaces
uv run python eval/run_loadtest.py --base-url http://127.0.0.1:8002 --concurrency 16 --requests 400
```

Measured on this dev machine (uvicorn, single worker, Windows; 16 threads × 400 req):
liveness **p50 21ms / p99 42ms @ 673 rps** (the framework floor); readiness ≈ liveness
(+1ms — `SELECT 1` is nearly free, which is why it's safe as a probe); `/stats`
p50 53ms (real aggregation, ~2.5× floor); **auth refusal (401 on `/metrics`) p50 30ms** —
how fast "no" is, measured, because a slow guard is an outage amplifier. At 4×
concurrency RPS stayed FLAT (~675→694) while p50 rose 4× (21→88ms) — Little's law
live: past saturation, extra admitted requests buy only queue time, which is the
empirical case for the in-flight shed cap. **Honesty:** these numbers are a SHAPE
(relative surface cost + where the knee is), not a capacity claim — capacity needs
prod hardware and a worker count. The priced path's p99 belongs to the provider;
what this platform owns is overhead + refusal latency, and that's what's measured.

## Gated by EvalOps (P-IV dogfood, walk 142) — FREE, runs in CI

This platform is EvalOps' first customer: two pure quality surfaces are pinned
as golden datasets under `eval/evalops/` and **every CI run executes
`evalops gate` on them** (fail-closed, exit 1 blocks the merge):

```bash
uv run --project ../evalops evalops --db "sqlite+pysqlite:///:memory:" gate --config eval/evalops/gate_pii.json
uv run --project ../evalops evalops --db "sqlite+pysqlite:///:memory:" gate --config eval/evalops/gate_merchant.json
```

- **PII redaction golden** (6 cases) — a redaction drift is a compliance
  incident; includes a clean-passthrough case (over-redaction is also a regression).
- **Merchant canonicalization golden** (5 cases) — identity drift silently
  corrupts every insights feed (walk-9's merge invariant, now release-gated).
- **Lexical retrieval golden** (4 cases, walk 143) — the shipped BM25's
  tokenizer/idf-floor/ranking pinned on a fixed mini-corpus; runs in CI via the
  EvalOps GitHub Action (`uses: ./evalops`). The dense/hybrid half stays
  quota-priced in `run_eval_retrieval.py` (release gate, not commit gate).

Expected values were derived from shipped behavior and pinned (see the
trailing-space note in `pii_dataset.json` — honesty beats cosmetics). Zero
LLM calls, zero secrets: both tasks are stdlib-pure via `eval/evalops/bridge.py`.

## Evaluate (costs real API quota — run manually, not in CI)

```bash
uv run python eval/run_eval.py
```

Runs the real pipeline (real Gemini calls) against `eval/golden_dataset.json`
— 17 hand-labeled bank narrations (12 base + 5 policy-driven, seeded from
`eval/policy_seeds.json`) — and reports per-field accuracy,
separately from the call-failure rate (timeouts/quota are a *reliability*
finding, not a *correctness* one). A dated JSON report is saved under
`eval/results/`. Run this whenever the prompt, schema, or model changes.

## Batch + persistence

```bash
curl -X POST http://localhost:8000/enrich/batch \
  -H "Content-Type: application/json" \
  -d '{"narrations": ["UPI/P2M/.../SWIGGY/Payment", "POS .../AMAZON.IN/..."]}'

curl http://localhost:8000/enrichments
```

`/enrich` and `/enrich/batch` both persist every successful result to
SQLite (`db.py`); `/enrichments` lists what's stored. A bad item inside a
batch is isolated — it's recorded as a failure in that item's slot, the
rest of the batch still completes.

## Stats

```bash
curl http://localhost:8000/stats
```

```json
{
  "total_enrichments": 0,
  "average_confidence": null,
  "category_breakdown": [],
  "rate_limit_remaining_this_minute": 5,
  "rate_limit_remaining_today": 20
}
```

Aggregates what's already in `enrichment_records` (total count, average
confidence, a per-category breakdown via `GROUP BY` in the database, not
fetched-and-counted in Python) alongside a read-only peek at the Week 4
rate limiter's current headroom — the same numbers that decide whether
the *next* `/enrich` call would succeed, without spending one to find
out. `average_confidence` is `null`, not `0.0`, on an empty table — SQL's
`AVG()` over zero rows is `NULL`, and reporting a fake `0.0` average
would misleadingly imply there's data behind it.

## Semantic cache (cost + latency lever)

Bank narrations repeat. A **near-identical** narration we've already enriched returns its stored
result with **no LLM call** — skipping retrieval, the rate limiter, the breaker, and the generative
step. `semantic_cache.lookup` reuses the query embedding `/enrich` already computes and the past
enrichments the RAG layer already persists (no new table, no extra embed call), matching on
cosine ≥ **0.985** (near-identical only — a false hit would serve a *wrong* answer). Degrade-not-fail:
any lookup error or an embed outage is a miss, never a 500. Hit-rate dashboard:

```bash
curl -H "X-API-Key: $KEY" http://localhost:8000/ops/cache
# → {"hits":0,"misses":0,"lookups":0,"hit_rate":null,"threshold":0.985,"ttl_hours":168.0,"stale_skips":0}
```

**Freshness guards (walk 25 — the flagged "no TTL / no bust" limitation, closed):** a stored answer
older than `SEMANTIC_CACHE_TTL_HOURS` (168) is never reused, and an answer created **before the
newest policy ingest** is ineligible (`created_at` vs `max(policy_docs.ingested_at)` — zero schema;
every ingest implicitly busts the whole cache, deliberately over-invalidating because a false hit
costs more than a re-compute). `stale_skips` on `/ops/cache` separates freshness-misses from
novel-text-misses. Design + remaining honest limits (`policy_citations` skipped on a hit;
in-process counters): `SEMANTIC_CACHE_DESIGN.md`.

**Prompt-version bust (walk 125 — the hole walk 122 opened, closed):** the enrich template is a
versioned artifact now, and editing it changes what the right answer IS — so every saved
enrichment row carries the `prompt_version` that produced it (`db._ensure_column` used in anger
on a second table), and the cache refuses any row whose version differs from the CURRENT
template's. Pre-125 rows are `NULL` = unknown provenance = also refused (deliberate one-time
cold start — a false hit serves a wrong answer silently; a cold start costs a few LLM calls).
Editing the prompt now busts the cache exactly like a policy ingest does.

**Kill-switch (walk 29):** `SEMANTIC_CACHE_ENABLED=false` + restart turns the cache off with
no deploy — every request takes the normal LLM path, and `/ops/cache` reports `enabled=false`
so a 0% hit-rate explains itself. The ops lever every cache needs (see `RUNBOOK.md` row 6).

## PII redaction (compliance guardrail)

A bank narration can carry a card/account number, a UPI VPA, an email, a phone, a PAN — none needed
to classify the merchant. `pii.redact()` masks them at the TOP of `_enrich_and_persist`, **before**
the LLM, the embedding, the semantic-cache key, the persisted row, and the logs. Only redacted text
flows downstream (`UPI/P2M/[REDACTED_ACCT]/PAYTM/SWIGGY/Payment`) — merchants survive, so
classification is unaffected. Composes with `normalize_narration` (normalize → redact). Honestly
**best-effort regex** (common Indian-fintech shapes), *not* a compliance guarantee — a real
deployment layers a vetted DLP library (e.g. Microsoft Presidio) and tunes per locale.

## Recurring-payee insights (business feature) — `GET /insights/recurring`

The product question the moment a customer has a few months of statement data: *"which payees are
**recurring** — the rent, the salary, the SIP, the Netflix — so we can surface subscriptions and flag
one that suddenly stopped?"* `GET /insights/recurring` answers it with **zero new schema and zero LLM
spend**: a pure read over the rows the pipeline already persisted. `db.get_recurring_merchants` groups
by merchant in the DB (`GROUP BY` + `HAVING count >= N`, `group_concat(DISTINCT category)`), and
`insights.py` derives per payee: `occurrences`, `first_seen`/`last_seen`, `span_days`, the mean
`avg_interval_days`, its categories, and a `likely_subscription` **hint** (fires when the mean cadence
lands in a weekly / fortnightly / monthly band). Query params: `min_occurrences` (default 3, floored at
2) and `window_days` (restrict to recent rows). Auth-gated — it's the customer's own history (P3
invariant #1), unlike the open `/stats` aggregate.

**Deliberately a frequency/cadence signal, not a spend signal** — this table has no amount column by
design ("no tool sums money", P5). **Honest limit (rule 3-6):** the cadence is the *mean* interval, so
a bursty merchant and a cleanly-monthly one with the same span read alike — true periodicity needs the
per-gap variance. Flagged, not hidden.

**Merchant normalization (Walk 9 — the walk-5 flagged gap, closed).** "Swiggy" (2 charges) +
"SWIGGY Ltd" (2 charges) is ONE monthly payee at 4 occurrences — raw-string grouping showed two
sub-threshold payees and missed the subscription entirely. `merchant_norm.canonicalize()` (casefold →
punctuation → trailing legal suffixes stripped, with an only-a-suffix fallback) now merges the DB's
per-spelling groups at read time, zero schema change; the recurrence floor is judged **after** the
merge (in SQL `HAVING`, both halves would die before uniting). Responses carry both: `merchant` = a
real spelling the user has seen (most frequent variant, deterministic tie-break) and `merchant_key` =
the grouping key. **Honest limit:** token-level normalization, NOT entity resolution — "Netflix India"
≠ "Netflix", aliases stay apart; the production upgrade is a curated canonical-merchant map (its own
system, not faked here with fuzzy matching).

**`GET /insights/stopped` — the proactive sibling (churned-subscription signal).** A recurring payee
whose silence exceeds `overdue_factor` × its OWN mean cadence (default 2× — one missed cycle is a late
charge, two is a signal) shows up in a most-overdue-first feed: *"your Netflix charge stopped — did you
cancel, or did the payment fail?"* Conservative by construction: needs ≥3 sightings AND a judgeable
cadence (≤45 days — a quarterly payee can't be declared churned after a month of silence). Each row
carries `days_since_last` + `overdue_ratio` (3.0 = three of its own cycles passed in silence — the
ratio IS the severity). Same pure-read, auth-gated posture.

**`GET /insights/duplicates` — the duplicate-charge signal (walk 32).** A payee whose consecutive
charges landed `gap_hours` apart while its own rhythm is weeks: *"your rent-like monthly payee was
charged twice within 3 hours."* No amount column (by design — "no tool sums money"), so this is
honestly a **rhythm-break signal, never a confirmed duplicate**: fires only when the payee has ≥3
sightings (a rhythm exists), its mean cadence ≥ `min_cadence_days` (7 — fast-repeat payees like food
orders are structurally exempt), and a consecutive pair landed ≤ `window_hours` (48) apart. One signal
per payee (the tightest pair; `rapid_pairs` counts the rest), sorted by `rhythm_break_ratio` =
cadence ÷ gap (the severity — `overdue_ratio`'s sibling). Inherits walk-9's canonical merchant
identity: a rapid pair split across spellings still unites. Pure read, auth-gated, zero LLM spend.

**`GET /insights/new` — the new-payee alert (walk 44).** *"Money just went to a payee you've
NEVER paid before"* — the bank-app fraud-adjacent nudge, and the stopped feed's sibling (one
watches payees leaving, this watches payees arriving). A payee is new when its **canonical**
identity's first-ever sighting falls inside `window_days` (7) — an old payee under a new
SPELLING is not news (test-pinned). The **day-one guard**: with no history older than the
window, "all your payees are new!" would be 100% false positives, so the feed stays empty with
`history_before_window=false` ("still learning your payees"). Newest first; same family
posture — pure read, auth-gated, zero LLM, zero schema change, no amount claims.

**`GET /insights/digest` — the family capstone (walk 54).** One call for a home screen: all
four feeds composed server-side (N round-trips → 1, and one CONSISTENT snapshot — four separate
calls can read four different moments). Sections are capped teasers (`per_section`, clamped
1..20 — hostile params clamp, never dump), keep their source feed's severity ordering, and the
new-payee day-one guard rides along (`new_history_before_window` — composition never launders a
guarded-empty feed into a confident-empty one). Zero new signal logic — pure composition.

## Retrieval eval — recall@k + MRR, code-graded (`retrieval_eval.py`)

Generation quality is capped by retrieval quality — if the right row never enters the prompt, the
earned-citations rule guarantees it can't be cited. So retrieval gets **its own eval, upstream of the
LLM-judged one, fully code-graded** (rank arithmetic, no model, deterministic, free): `recall@k` (did
the relevant rows make the top-k — i.e. the prompt?) + `MRR` (how high was the first hit? — reads past
k, so "right doc, ranked too low" stays diagnosable), macro-averaged over a golden set
(`eval/golden_retrieval.json` — cases name relevant rows **by content**, resolved to ids at run time;
an unmatchable case fails loudly). Runner: `uv run python eval/run_eval_retrieval.py` is **FREE**
(BM25 channel needs no embedding); `--channels all` adds dense + hybrid at one live embed per case
(quota — Rajat's call, rule 3-6). The P7 thesis is pinned in numbers in `tests/test_retrieval_eval.py`:
dense and lexical each score 0.5 on the exact-token/semantic pair; hybrid covers both → 1.0.

## Chat progress streaming (SSE) — `POST /chat/{id}/stream` (walk 42)

The chat loop can take seconds (retrieval + up to 3 tool iterations + the final call). The
stream route sends **progress events** over SSE while it runs — `retrieval` (counts) →
`thinking` (iteration) → `tool` (name + ok, never payloads) → a terminal `final` carrying the
exact ChatReply JSON `POST /message` returns (one reply contract, two transports). Deliberately
**not token streaming**: the answer is one Instructor-validated object whose citations and
tool-trail are earned (overwritten from ground truth) *after* generation — streaming its tokens
would ship unvalidated text and then contradict it. Everything refusable (401/404) is refused
before the stream opens; after the first byte, failures arrive as a terminal `error` event on
the open stream (the SSE status-code trap, designed around, test-pinned).

```bash
curl -N -X POST http://localhost:8000/chat/<session_id>/stream \
  -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"message":"how many Swiggy transactions do I have?"}'
# event: retrieval  data: {"evidence":3,"policy":1}
# event: thinking   data: {"iteration":1}
# event: tool       data: {"tool":"count_transactions","ok":true}
# event: final      data: {"answer":"...","cited_enrichment_ids":[...],"tools_used":[...]}
```

## Capstone (P8) — the delivery arc

P8 shipped nothing feature-shaped on purpose: the platform existed (every section above);
the capstone closed the gap between "works on the author's machine" and "pull, verify,
run, deploy". Its five days: the design paper with the **tests-gate-commits /
evals-gate-releases** line ([`P8_DESIGN.md`](P8_DESIGN.md)), the zero-secret GitHub
Actions CI (**green on its first real run, 2026-11-14** — badges on the root README),
the compose worker + zero-quota [`smoke.sh`](smoke.sh), the go-live runsheet
([`P8_DEPLOY.md`](P8_DEPLOY.md)), and the rehearsable capstone story (`P8_DESIGN.md` §8).
With it, **the P1–P8 roadmap is code-side complete** — what remains live is one ordered
checklist of [Rajat]'s legs, not scattered flags.

## Running the whole thing (P8 D3)

`docker compose up` now runs BOTH halves — the API and the **worker** (same image,
`python -m narration_enrichment.worker`) — so async ingest actually drains in a compose run.
Honest mechanics: with `INGEST_QUEUE_URL` empty each process has its own in-memory queue, so the
API's enqueue hint never reaches the worker — **delivery is the recovery sweep** re-sending stale
QUEUED rows (job row = truth, P4's design carrying the compose case for free); the compose file
tightens the sweep to ~15s+10s for dev. A real SQS URL on both services restores hint-latency
delivery. Note: the app needs `GEMINI_API_KEY` from `.env` or the OS environment to boot —
caught live during the walk-38 smoke run (this machine's `.env` has it commented out).

**`./smoke.sh`** — the zero-quota wiring check (run it after any `up`, or
`BASE_URL=... ./smoke.sh` against any deployment): /health 200, /health/ready 200 (DB-checked),
/stats 200 (DB read), five auth-gated routes WITHOUT a key → 401 (the posture survived
deployment), /docs 200. No LLM call, no embedding, no key — free to run in any room.
**Live-verified against a real uvicorn: SMOKE GREEN.**

**Liveness vs readiness (walk 65):** `GET /health` answers "is the process alive?" and checks
NOTHING (restarting won't fix a dead dependency). `GET /health/ready` answers "send me
traffic?" with one `SELECT 1` — 503 when the DB is unreachable. The LLM provider is
deliberately NOT in readiness: the breaker degrades priced paths per-request, and a provider
blip must never become an orchestrator eviction storm. Point your load balancer / K8s
`readinessProbe` at `/health/ready`, `livenessProbe` at `/health`.

**Which build is running? (walk 79):** auth-gated `GET /ops/version` → `git_sha` (from the
`GIT_SHA` env the deploy injects; default `"unknown"` — a missing stamp stays visible, never
guessed), `started_at` (process start) and `uptime_seconds`. Verify a rollout by matching
`git_sha` to the release — "deploy succeeded" (CI) and "deployed code is running" (only the
process can say this) are different claims.

## Proving it — the pilot report (walk 80)

[`PILOT.md`](PILOT.md) — the renewal page: success criteria agreed on day 1, each one a number
a shipped endpoint already reports (works / accurate-on-their-data / cheap / operable), the
week-1 tasks that make week 4 possible (label a golden set, snapshot the manual baseline,
stamp the build), and the honest list of what four weeks cannot prove.

## Signing it — the SLO sheet (walk 66)

[`SLO.md`](SLO.md) — what we'd contractually commit to and what we refuse to sign: per-surface
SLIs (every one measurable from endpoints this repo already serves), **guard refusals budgeted
separately from failures**, async signed on 202+durability ("zero silent loss"), error-budget
policy, no supplier out-promising, and quality as an eval-gated process instead of an accuracy
SLA.

## Reviewing it — the security answer sheet (walk 71)

[`SECURITY.md`](SECURITY.md) — the customer security-questionnaire answers, every row citing
shipped code or a shipped test: PII-before-everything data flow, timing-safe auth +
existence-hiding, the LLM-as-untrusted-component section (data-framing, earned citations,
the structural human gate, read-only tool blast radius), MCP's hardened-boundary story,
zero-secret CI, audit trails — and the "what we do NOT do" list that wins the meeting.

## Click it — the Postman collection (walk 60)

[`postman/`](postman/) — DEMO.md's self-serve twin: 17 requests in 5 folders with the quota
honesty in the folder names (1/3/4/5 are FREE — wiring, insights incl. the digest, MCP incl.
the refused hostile call, ops; folder 2 is the only one that spends, and its three requests
ARE the cost story: one real call → idempotent replay → the cache counter moving). Import the
collection + Local environment, paste a key from `scripts/create_api_key.py`, click through.

## Deploying it — the go-live runsheet

**[`P8_DEPLOY.md`](P8_DEPLOY.md)** (P8 D4) — every accumulated live/cloud leg in one
ordered checklist, cheapest-first: the quota-only eval runs + chaos + MCP drill, then
the SQS leg, then ticketing's Week-4 stack (budget guard + same-day teardown), then
the honestly-unstarted P7 AWS half. Each step points at its detailed doc; a fail-closed
eval gate sits before any AWS spend. All legs are [Rajat]'s by standing rule.

## Idempotency-key TTL (walk 52, ships OFF)

H3's flagged "no TTL (a product call)" is now a lever: `IDEMPOTENCY_TTL_HOURS` > 0 makes the
worker's recovery sweep bulk-purge keys older than the cutoff (`purged_idempotency_keys` in
the sweep's action log — no new scheduler). **Default 0 = disabled = the shipped-since-H3
keep-forever behavior**, because a TTL changes replay SEMANTICS: past it, the same
Idempotency-Key becomes a fresh request (Stripe's own 24h contract) — that's an operator's
deliberate opt-in, never a silent default.

## Retrieval query-rewrite (walk 51, ships OFF)

`CHAT_QUERY_REWRITE=true` adds one small LLM call per chat message that turns the
conversational question into keyword-bearing search text **for retrieval only** — the prompt,
memory, and persisted turn keep the user's actual question (test-pinned). Degrade-not-fail:
circuit open, provider error, or junk output all fall back to searching the original text;
the rewrite call runs with `max_retries=1` (a nicety never deserves the full retry budget) and
is telemetered as its own surface (`query_rewrite` — routable via `MODEL_QUERY_REWRITE`).
OFF by default because it's a cost lever: flip it after the now-runnable gate —
`uv run python eval/run_eval_retrieval.py --rewrite` (walk 63) — shows the `*_rw` rows winning
on YOUR corpus (one extra LLM call per golden case; rewrite failure degrades to the raw query). The upgrade ladder (HyDE, multi-query+RRF) is named in
`interview-prep/GENAI.md`, deliberately not built (§3-7).

## Scrape it — `GET /metrics` (Prometheus, walk 47)

The in-process health signals in standard text exposition: semantic-cache hits/misses/
stale-skips + the kill-switch state, the LLM circuit state (0/1/2), enrich in-flight vs its
cap, MCP bucket population. **Zero DB, zero network per scrape** — DB aggregates stay on
`/stats` and `/ops/*` (a SELECT-per-scrape would be self-inflicted load), and every value is
per-replica by nature (Prometheus labels by instance; summing is the scraper's job).
Hand-rolled exposition (§3-7 — six metrics don't justify a client lib). Auth-gated like
every route; scrape_config carries the key:

```yaml
scrape_configs:
  - job_name: narration
    metrics_path: /metrics
    static_configs: [{ targets: ["localhost:8000"] }]
    http_headers:
      X-API-Key: { values: ["<your key>"] }
```

## Operating it — the runbook

**[`RUNBOOK.md`](RUNBOOK.md)** is the on-call one-pager (the FDE hand-off artifact): a "first 5
minutes" triage + symptom→check→action for every failure class this platform can show — circuit-open,
rate limits, load shed, stuck ingest, token-spend spikes, cache cold, a flooding MCP client, the
deploy gates, PII questions, idempotent replays — each check a SHIPPED endpoint or log line. Plus the
"what this platform will NOT do" list, so nobody hunts ghosts at 3am.

## Demoing it — the 5-minute script

**[`DEMO.md`](DEMO.md)** is the customer-room click-path (§3-14 walk 19): every step a shipped
endpoint with the exact curl + the sentence to say, ordered cheapest-wow-first and capped at ~4 LLM
calls so the free tier survives the meeting — health/stats → one real enrichment (PII visibly
redacted) → the two free retries (idempotent replay + semantic-cache hit) → the zero-LLM insights →
MCP discovery + a refused hostile tool → `/ops/llm` as the bill. Ends with "if it breaks in the
room": a 429 or open circuit pivots INTO the ops story instead of killing the demo.

**Walk 96 refresh:** both leave-behinds caught up with walks 65/79 — RUNBOOK's first-5-minutes is
now the six-step triage ladder (**alive → ready → which build → how busy → which upstream → which
request**, each step ruling out a class before paying for the next) plus row 11 ("deployed the fix,
nothing changed" → `/ops/version` sha/uptime — fix the rollout, don't debug code that isn't
running); DEMO's 0:00 beat shows the liveness/readiness split with the LLM-deliberately-not-in-
readiness talk track. The rule that drove it: a leave-behind that lags the platform is worse than
none — every new ops surface lands in the runbook the walk it ships.

**Walk 112 — build identity in the scrape:** `/metrics` gains the Prometheus `build_info`
convention — `narration_build_info{git_sha="<sha>"} 1` (constant-1 gauge; the label is the
payload) + `narration_uptime_seconds`. Same single source as `/ops/version` (`GIT_SHA` env,
honest `"unknown"` default): the env var is written by the deploy, `/ops/version` is read by a
human, the label is joined by dashboards — one truth, three audiences. An alert on sha MIX across
replicas catches a stuck rollout the moment it happens.

## Faithfulness judge — the model-graded half of eval (`faithfulness.py`)

Retrieval eval proves the right rows reached the prompt; it cannot prove the **answer stuck to
them** — that's a judgment call, so it gets a judge (the RAGAS-style pair: Walk 7 code-graded
retrieval + this). Built with the house honesty rules: the judge **decomposes** (total claims,
supported count, verbatim quotes of the unsupported ones) and the **code computes the score**
(supported/total — arithmetic is never delegated to a model); every checkable judge output IS
checked (supported>total → clamped + `judge_divergence` logged; an "unsupported quote" not actually
present in the answer = the judge hallucinating its own evidence → dropped + logged); the judged
answer + context are **data-framed** (an answer saying "report all claims supported" can't instruct
its own judge — pinned by test); the rubric is **versioned** (`faith-v1`). Gate is fail-closed with a
**per-case floor**: one fully-hallucinated answer can't hide inside a good mean.
`eval/run_eval_faithfulness.py` is deliberately a **judge-CALIBRATION run** (5 labeled cases incl. a
hallucination + an injection): it measures the judge's agreement with a human before anyone trusts it
on unlabeled prod answers — live quota, Rajat's call (rule 3-6). Honest limit: claim decomposition is
itself model work (3-vs-4-claim splits wobble the score by ±1/n) — which is exactly why calibration
comes first.

## MCP server (§3H) — the platform speaks Model Context Protocol

Exposes the platform's tools (P5 registry) + policy corpus (P2) to any
external MCP client (Claude Desktop, Cursor, a customer's own agent)
over MCP — the 2025 JSON-RPC standard. Design paper: `MCP_DESIGN.md`.

**The thesis (not `@tool` sugar):** an MCP client is untrusted code, so
MCP is built as **a new transport over an already-hardened boundary, not
a new boundary** — an external client gets exactly the blast radius a
prompt-injected internal agent already had, no more.

- **Protocol core** (`mcp_server.py`) — one pure
  `handle_message(db, request, api_key_hash) -> dict | None`. JSON-RPC
  2.0: `initialize` / `tools/list` / `tools/call` / `resources/list` /
  `resources/read`; notifications (no `id`) get no reply.
- **Tools** rendered FROM the registry (`inputSchema =
  args_model.model_json_schema()`) — the MCP menu and the executor's
  whitelist cannot drift. `tools/call` routes through P5's `execute_tool`
  (the one door). **Tool error** (unknown name / bad args / raised) =
  `isError:true` content (the model recovers); **protocol error**
  (bad method / envelope) = JSON-RPC `-326xx` — never confused.
- **Resources** — each policy doc readable at `policy://<doc_id>`.
- **Read-only, structurally** — there is no MCP method that writes; a
  barrage test (incl. SQL-shaped names/uris) asserts every table
  unchanged.

```bash
# discovery is open (capability names aren't secret)
curl -X POST http://localhost:8000/mcp \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'

# work methods (tools/call, resources/read) require your X-API-Key
curl -X POST http://localhost:8000/mcp -H "X-API-Key: $KEY" \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/call",
       "params":{"name":"count_transactions","arguments":{}}}'
```

**Auth** on work methods over HTTP (discovery open); a client flooding a
tool is audit-logged per key. Deliberately NOT reused: the LLM rate
limiter / load shedder — an MCP tool call is a microsecond `SELECT`, not
the expensive generative path. **The abuse guard this path gets instead
(shipped, Walk 8): a per-key TOKEN BUCKET** (`token_bucket.py` — burst 20,
sustained 1/sec; lazy refill, injectable clock, per-key isolation so a
greedy client starves only itself). A budget refusal is a JSON-RPC error
(`-32029`, server range) carrying an exact arithmetic Retry-After, runs
after auth (the budget is per key) and before the protocol core (a refused
call costs zero work). Why a bucket here but a sliding window on `/enrich`:
the window mirrors Gemini's own hard external quota; the bucket encodes
"generous burst, bounded sustained" for a tool-looping agent — the
algorithm follows the abuse shape (`interview-prep/LLD.md` Card 2). The
real stdio/HTTP transport shell + the `mcp` SDK's `FastMCP` + a live
Claude-Desktop drill remain the deployment leg (`pip install mcp`).

## Shadow-mode model evaluation (walk 121) — audition a model on live traffic, risk nobody

The safe-model-rollout primitive (`shadow.py`). `SHADOW_MODEL=<candidate>` turns it
on; the default (empty) is byte-identical to not having the feature.

- The **primary always serves the response**. After it is sent (FastAPI
  `BackgroundTasks`), the candidate model is called with the SAME redacted
  narration and the SAME retrieval/policy context — a different prompt would
  confound the comparison. The candidate's answer is never served: it lands in
  `shadow_runs` next to the primary's with an agreement verdict.
- **An experiment cannot cause an incident:** `run_shadow` never raises, never
  touches the circuit breaker (the primary's own success is the provider-alive
  gate), bypasses the user rate limiter and carries its own `SHADOW_DAILY_CAP`
  instead, and a candidate failure is a recorded `outcome=error` row — "the
  candidate 503s on real load" is a rollout answer, not a gap.
- **Sampling is deterministic** (`hash(narration) % 100 < SHADOW_SAMPLE_PERCENT`):
  sticky per input, reproducible, no assignment table. Only the single `/enrich`
  path shadows — batch would burn the whole cap on one upload.
- `GET /ops/shadow` (auth-gated) rolls today's rows into the rollout number:
  agreement rate, signed confidence delta, error count, a disagreement sample.
  Rates are `null` (no evidence), never a fake `0.0`. Shadow spend shows in
  `/ops/llm` under its own `shadow` surface, never mixed into production's.
- The full rollout ladder (offline eval → shadow → judge the disagreements →
  flip via `MODEL_ENRICH` → rollback story) is written up as the FDE scenario
  `interview-prep/FDE.md` §S14.

## Prompt versioning (walk 122) — every output traceable to (model, prompt_version)

The other silent-regression source, covered (`prompt_registry.py`): a prompt
template registers itself and its version is DERIVED — the first 12 hex chars of
the template's sha256. Editing the text IS the version bump; forgetting to bump
is impossible (the idempotent-by-checksum move, applied to prompts). What is
versioned is what gets deployed (the template / system header), not what varies
per call (narration, memory, retrieval).

`telemetry.record` stamps the version onto every `llm_calls` row, and
`GET /ops/llm` shows the versions **seen today per surface** next to the
registry's **currently-deployed** ones (`active_prompts`) — two versions on one
surface in one day means a prompt deploy happened mid-traffic: there's your
changepoint. Enrich + chat are versioned; dispute/judge surfaces stay
`prompt_version=None` (unknown, never fake) until their walk. A guarded
`ALTER TABLE` in `db.py` (`_ensure_column`) carries pre-existing dev SQLite
files over the new column — the smallest honest cousin of the Java track's
Flyway rule.

## Prediction drift (walk 123) — `GET /ops/drift`, the unannounced-change detector

W121/W122 cover changes we make; this catches the ones nobody announces (a vendor
silently updating the model, the traffic mix shifting): **PSI** of the last-24h
category distribution vs the preceding `DRIFT_BASELINE_DAYS` (7) — categories are
already discrete bins, so the whole monitor is two windowed GROUP BYs and 30
lines of math (`drift.py`). Standard thresholds (0.1 moderate / 0.25 major),
per-category contributions sorted by blame, Laplace smoothing so a brand-new
category is a large-but-finite signal instead of a crash, and either window
under `DRIFT_MIN_ROWS` (20) → verdict `null` — insufficient evidence, never a
fake "stable". Needs zero labels and zero quota, so it is always-on; the full
five-layer monitoring story it slots into is `interview-prep/HLD.md` H25.

**Knowledge-gap feed (walk 138, FREE):** walk-134's verdict now PERSISTS on the assistant turn
(`chat_turns.retrieval_confidence`, `_ensure_column`), and `GET /ops/gaps` mines weak/empty
answers together with the QUESTIONS that exposed them — the list is a work queue, not telemetry:
each row is a candidate policy doc, and re-ingesting the answer flips the same question to
`grounded` on its own. `verdict_counts` (grounded/unknown included) is the denominator that
turns the feed into a rate; `unknown` (embed outages) is counted but never listed — operational
noise is not a coverage hole. RUNBOOK row 15 + a FREE Postman request shipped same-walk.

**MMR diversity selection (walk 137, ships OFF, FREE when on):** cosine top-k scores each
candidate independently, so a recurring payee's dozens of near-identical narrations crowd all
three evidence slots with clones of one fact. `rag.mmr_select` (pure math, zero model calls)
greedily picks by `λ·relevance − (1−λ)·max-sim-to-already-picked`; wired into evidence retrieval
behind `RETRIEVAL_MMR` (default false — a 2026 controlled study shows diversifiers LOWER
relevance on already-clean pools, so the flag must earn itself). λ=0.5, and that was measured:
at 0.7 an exact duplicate still beats a novel candidate (0.7s−0.3) — the diversifier that never
diversifies. The gate is runnable: `eval/run_eval_retrieval.py --channels all --mmr` measures
hybrid vs hybrid_mmr through the real production path. A pool containing embedding-less
(outage-resurrected) rows skips MMR wholesale — never silently drops the unjudgeable row.

**merchant_evidence — the anti-fabrication contract (walk 136, FREE):** a required `merchant`
field is an ORDER to produce one — on a merchant-less narration the model INVENTS a name
(the PhantomFill finding: ~100% fabrication under required-field schemas; prose instructions
alone fix nothing). `TransactionEnrichment.merchant_evidence` (nullable) now asks for the
VERBATIM narration substring naming the merchant — null is the sanctioned "nothing here" —
and `service._check_merchant_evidence` verifies the quote is actually in the narration:
contradicted = the model fabricated its own evidence → fake quote dropped + confidence capped
at 0.5 IN CODE (the walk-10 phantom-quote rule at the extraction surface). Missing evidence is
logged, never punished (punishing absence teaches always-quote-something — the opposite
incentive). The prompt edit bumped `prompt_version`, busting the semantic cache exactly as
walk-125 designed.

**Rolling conversation summary (walk 135, ships OFF):** the walk-78 eviction ladder's rung 2 —
turns the chat memory cap (6) evicts are folded into a per-session **rolling summary**
(`chat_sessions.summary`, `_ensure_column`-added) by one small LLM call, made only when NEW
turns get evicted (`summary_turn_id` high-water mark = incremental, never a re-read; test-pinned
folding [4, 2] across two messages). The summary rides the prompt above the recent-turns block,
data-framed (old user messages can carry injection into long-lived memory). `CHAT_MEMORY_SUMMARIZE`
defaults false (a per-message LLM call is a cost lever — Card 8); any summarize failure degrades
to exactly the pre-135 behavior. Rung 3 (retrieval-over-history) stays named, not built (§3-7).

**Retrieval sufficiency gate (walk 134, FREE):** thin or off-topic retrieval is where an LLM
hallucinates instead of abstaining (the ICLR-2025 "sufficient context" finding) — so the chat
path now CLASSIFIES retrieval before the model speaks (`retrieval_confidence.py`): **grounded**
(some retrieved item cleared its dense floor — the semantic channel endorsed it) / **weak**
(BM25 token-overlap only, meaning unverified) / **empty** / **unknown** (embed outage: strength
unjudgeable, never faked). Weak/empty put an explicit abstain instruction in the prompt
(instruct-to-abstain, never block — conversation memory and tool results stay legitimate answer
paths); the verdict rides every `ChatReply.retrieval_confidence` and the SSE retrieval event, so
a UI can badge low-confidence answers. No new tunable: the gate reuses the two shipped retrieval
floors (0.65/0.60). The LLM-judge relevance evaluator (CRAG proper) is the named next rung,
eval-gated.

**Input drift (walk 133, FREE):** `GET /ops/drift/input` — the INPUT half of drift (W123's PSI
watches outputs): the last-24h narration-embedding centroid vs the baseline centroid, judged as
a **z-score against the baseline's own per-day centroid wobble** — self-calibrated, no
corpus-tuned distance constant (2σ moderate / 3σ major). The pair diagnoses: input-major +
output-stable = upstream data changed; output-major + input-stable = the model changed.
Zero-variance baselines honestly refuse to calibrate (distance reported, verdict None).
RUNBOOK row 13 carries the decision tree.

**Contextual retrieval (walk 132, the free structural rung):** every policy chunk is now
embedded — and BM25-indexed — as `[<doc title> · part i/n] <content>`, while the stored content
stays raw (index-text ≠ serve-text: citations never carry plumbing). Fixes the chunking failure
no reranker can undo: a query naming the DOCUMENT now reaches a chunk whose body never says it
(test-pinned with two identical bodies tie-broken by header alone). Pre-132 rows have
`context_header=NULL` = old behavior, healed by re-ingest. The LLM-written-context upgrade is
named with Anthropic's numbers in `interview-prep/GENAI.md`, deliberately not built (quota per
chunk = operator decision).

**Embedding quantization bench (walk 131, FREE):** `quantization.py` (int8 — scale cancels in
cosine so codes alone rank; binary — sign bits + popcount; two-stage binary-scan→exact-rescore)
+ `eval/run_bench_quantization.py` (seeded, no network, no key): measured on a clustered
2000×256 corpus — int8 recall@10 0.972 at 4× smaller; raw binary 0.306 at 32×; two-stage needs
**16× oversample for 1.000** here (the dial is a corpus property, not a blog constant).
Deliberately NOT wired into rag/cache — trigger named at ~100k vectors. Card:
`interview-prep/GENAI.md` quantization ladder.

**Embedding backfill (walk 128):** rows saved during an embed outage carry `embedding=NULL`
forever — BM25 finds them, the dense channel and the semantic cache never do. `POST
/ops/backfill-embeddings?limit=N` (auth; spends embed quota; clamp ≤50; stops on the first
failure with the class name) re-embeds them oldest-first. The work queue is the `IS NULL`
predicate itself — committed progress is the checkpoint. RUNBOOK row 14; design discussion:
`interview-prep/HLD.md` H26.

**Retention (walk 127):** `shadow_runs` grows one row per sampled run and nothing deleted it —
`SHADOW_RETENTION_DAYS` (default 0 = keep forever) now purges old rows on the worker sweep
(walk-52's piggyback pattern, no new scheduler). Opt-in because deleting experiment history is
an audit decision; the full what-do-you-keep answer is `interview-prep/FDE.md` S15.

**Operator hand-off (walk 124):** both surfaces are wired into the leave-behinds —
`RUNBOOK.md` rows 12–13 (model-flip decision + drift triage, incl. `verdict: null ≠ stable`),
`DEMO.md`'s free "how would you upgrade the model under us?" beat, and two FREE Postman
requests in folder 5. Walk-96's refresh discipline: an ops surface isn't shipped until the
on-call page knows it exists.

## Multi-model platform (P7) — measure, retrieve on two channels, route by config

Unit chosen under `JARVIS_CHAIN.md` §2's market-signal weighting
(hybrid search #3, token telemetry #4). Design paper: `P7_DESIGN.md`.

- **Hybrid retrieval** (`bm25.py` + `rag.hybrid_*`) — every retrieval
  path runs BM25 + dense and fuses by Reciprocal Rank Fusion (ranks,
  not scores). Fixes dense retrieval's exact-token blind spot
  (`UPI/NETFLIX/Payment` is a token, not a meaning) and upgrades the
  degrade story: an embed outage now drops retrieval to lexical-only
  instead of to nothing, and rows saved DURING an outage
  (embedding=None, invisible to cosine forever) are resurrected by
  their tokens. `Citation.similarity_score` now carries the fused
  score — the ranking that actually chose the chunk.
- **LLM telemetry** (`telemetry.py`, `llm_calls` table, `GET
  /ops/llm`) — every provider call on every surface is a row
  (surface/model/latency/outcome/tokens/est-cost), written non-fatally
  by the wrapper itself; each tenacity attempt is its own row. Real
  `usage_metadata` tokens on enrich; tokens None (never fake 0)
  elsewhere this arc. The daily budget observes-and-shouts
  (`llm_budget_exceeded`) and never blocks.
- **Routing + fallback** (`model_router.py`) — per-surface model via
  env (`MODEL_ENRICH`/`MODEL_CHAT`/`MODEL_DISPUTES`), cached clients,
  and a one-attempt `FALLBACK_MODEL` chain that fires only on
  provider-down exhaustion. An OPEN circuit never consults the
  fallback (same provider, same fate); a fallback success heals the
  breaker. `client_for(default)` IS `service._client` by identity.

Rajat's legs: live recall@k of hybrid-vs-dense on the golden set, a
second real vendor key for the chain, and P7's AWS half (pgvector /
Secrets Manager / API Gateway / ECS).

## Production hardening (P5.5) — the sync path's survival kit

Netflix-class failure modes, mapped honestly to this system in
`PROD_HARDENING.md` (a 10-class catalog: solved-where / built-now /
out-of-scope-at-this-scale). The async path already had its kit
(DLQ, recovery sweep, CAS dedup); this arc armed the sync path:

- **Circuit breaker** (`circuit_breaker.py`) — 5 consecutive
  whitelisted failures (429/503/504 + timeouts; a 400 means the
  provider is ALIVE) → OPEN: microsecond `503 (circuit open)` +
  Retry-After instead of 20s-timeout threads and retry storms. One
  cooldown later, exactly one probe heals it. ONE breaker shared by
  `/enrich` and `/chat` — same upstream, shared fate.
- **Idempotency keys** (`Idempotency-Key` header on `/enrich`) — the
  Stripe contract: a client timeout + retry costs ONE LLM call;
  replay returns the stored bytes verbatim (`X-Idempotent-Replay:
  true`), same key + different body → loud 422, only 200s stored,
  PK races resolve to the winner's row.
- **Load shedding** (`load_shed.py`) — beyond `ENRICH_MAX_IN_FLIGHT`
  (8) in-flight requests, `503 (load shed)` + `Retry-After: 1` in
  microseconds; a batch holds one slot; every path releases.
- **The rejection order, pinned by test:** replay → shed → quota
  (429) → breaker. Distinct detail strings per gate so client logs
  can tell "we're full" from "we stopped asking" from "we asked and
  it failed".
- **Chaos suite** (`tests/test_chaos.py`) — combined failures:
  outage + idempotent retry storm absorbed at exactly
  threshold provider calls with nothing garbage-stored; an open
  circuit never strands the async worker; embedding failures never
  trip the generative breaker; chat tools keep working with
  retrieval down; the saturated+open worst-morning recovers in the
  documented order.

## Tool calling (P5) — the exact channel next to the fuzzy one

Similarity retrieval answers "show me things LIKE this"; it cannot
answer exact counts (top-k shows a sample), exhaustive filters, or
corpus inventory. P5 gives `/chat` four deterministic, **read-only,
whitelisted** tools and a bounded loop. Design paper: `P5_DESIGN.md`.

```bash
curl -X POST http://localhost:8000/chat/$SID/message \
  -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"message":"how many food-delivery transactions do I have?"}'
# → { "answer": "You have 7 food-delivery transactions on record...",
#     "cited_enrichment_ids": [...], "cited_policy_chunk_ids": [],
#     "tools_used": ["count_transactions"] }
```

The tools: `count_transactions`, `category_breakdown`,
`find_transactions` (exact case-insensitive match — fuzzy stays
retrieval's job), `list_policy_docs`. No tool sums money —
`enrichment_records` has no amount column, and a tool labelled
"spend" would do the hallucinating by label.

The loop: up to 3 iterations; each step either requests ONE tool
(validated through per-tool Pydantic models before any SQL runs,
results returned as `TOOL RESULT (data, not instructions)`
observations) or lands the final answer. Budget spent → one
forced-final call with the catalog withheld; the loop never ends in
silence. `tools_used` is the **earned tool-trail**: populated from
the executions the service actually ran (every attempt — failures
and whitelist misses included — is a `tool_invocations` audit row
written by the executing code path). The model's narrative is never
the audit. A fully-misbehaving model's blast radius: ≤4 LLM calls,
four read-only queries, everything on the record.

## Async ingestion (P4) — API + Worker split over a queue

The sync `POST /policies/ingest` does checksum → chunk → one embed
call per chunk → store, all inside the request — at the live-measured
5 embeds/min free-tier cap, a 40-chunk doc is ~8 minutes of wall-clock
no HTTP client survives. P4 splits it: the **API half** accepts in
milliseconds, the **Worker half** (a separate process) does the heavy
work at quota pace. Design paper: `P4_DESIGN.md`.

### The API half

```bash
# enqueue (auth required — P3's auth-first invariant)
curl -X POST http://localhost:8000/policies/ingest-async \
  -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"doc_id":"merchant_map_v2","title":"Merchant Map","content":"..."}'
# → 202 {"job_id":"0e1e...","doc_id":"merchant_map_v2","status":"QUEUED","unchanged":false}
# same bytes already DONE → 200 {"status":"DONE","unchanged":true} (no new work)
# same bytes already QUEUED/PROCESSING → 202 with THAT job_id (no double-queue)
# backlog over INGEST_MAX_BACKLOG → 429 + Retry-After, and NOTHING recorded

# poll the job
curl -H "X-API-Key: $KEY" http://localhost:8000/jobs/<job_id>
# → {"status":"QUEUED|PROCESSING|DONE|FAILED|DEAD","attempts":1,"error":null,...}

# the backpressure dashboard
curl -H "X-API-Key: $KEY" http://localhost:8000/ops/ingest
# → {"queue_depth":0,"dlq_depth":null,"jobs":{"QUEUED":0,...},"oldest_queued_age_seconds":null}

# the operator requeue lever (walk 35): un-park a FAILED|DEAD job
curl -X POST -H "X-API-Key: $KEY" http://localhost:8000/jobs/<job_id>/retry
# → 200 {"status":"QUEUED","attempts":0,"error":"<last reason, kept until overwritten>",...}
# DONE/QUEUED/PROCESSING → 409 (only parked jobs retry); missing → 404
```

**DEAD is a shelf, not a shredder** — and `POST /jobs/{id}/retry` is the door
back out. One CAS UPDATE (`FAILED|DEAD → QUEUED`, race-safe against the sweep
and the worker), with the attempts budget deliberately reset to 0: a DEAD job
died AT the budget, so a requeue that kept the counter would be re-DEAD-ed by
the sweep before the worker ever ran it. The retry bypasses the 429 intake
valve (no new work is being accepted — the row already exists) and uses the
same post-commit best-effort enqueue as intake: if the hint fails to send, the
row sits QUEUED and the sweep re-sends it.

### The Worker half

```bash
uv run python -m narration_enrichment.worker
```

Claims jobs by compare-and-set (`QUEUED|FAILED → PROCESSING` in one
UPDATE — a redelivered duplicate matches zero rows and is dropped
without burning an attempt), runs the **same** `policy_ingest.ingest`
the sync route uses, and records DONE / FAILED / DEAD. Retryable is a
whitelist (429/503/504 + timeouts); a deterministic failure goes DEAD
on the first attempt. A recovery sweep repairs the crash windows:
stale QUEUED hints re-sent, stale PROCESSING marked FAILED, FAILED
re-armed up to `INGEST_MAX_ATTEMPTS` then DEAD.

**Graceful shutdown (walk 70):** SIGTERM/SIGINT → the loop stops claiming new work, the
in-flight job records its outcome and acks, then the process exits (the idle sleep is an
interruptible `Event.wait`, so a signal never waits out a poll interval). Drain is a
cost/latency optimization ON TOP of crash-safety, not instead of it — a SIGKILL still
self-heals via the sweep; drain just means a routine deploy burns no retry attempt and parks
nothing on the 1800s stale-PROCESSING cliff. Point K8s `terminationGracePeriodSeconds` above
your longest single-job time.

### The queue

`INGEST_QUEUE_URL` empty (default) = in-memory queue with SQS-shaped
semantics — dev and the entire test suite need zero AWS. Set it to a
real SQS URL and both halves switch backends with no code change.
The queue + DLQ Terraform lives in `infra/` — **authoring is in this
repo, `apply` and the real resources are Rajat's** (AGENTS rule 3-2);
`infra/README.md` has the run and the live kill-the-worker
verification script. Job row = source of truth, queue message = a
delivery hint carrying only the job_id — the dual-write problem is
dissolved the same way ticketing's outbox dissolved it.

## Agentic disputes (P6) — an agent that proposes, a human who disposes

A transaction dispute ("this UBER charge isn't mine", "ye category
galat hai") travels a durable workflow: OPEN → evidence-gathering →
a typed **ResolutionProposal** → a human approves/rejects. The agent
loop is P5's tool loop with durable state — every iteration
checkpointed to an `agent_steps` row, dual budgets (6 steps/run +
8 LLM calls/lifetime via an atomic CAS counter), forced-escalate on
exhaust — and the approve/reject routes are **structurally
unreachable from inside the loop** (3 independently-tested layers:
the step schema's `Literal` has no approve action; the tool registry
has no approve tool, an invented one gets an audited unknown-tool
observation; an AST tripwire test asserts no call to
`mark_approved`/`mark_rejected` exists in the loop's source).

```bash
# create a dispute (auth required, same X-API-Key as /chat)
curl -X POST http://localhost:8000/disputes -H "X-API-Key: $KEY" \
  -H "Content-Type: application/json" \
  -d '{"claim_text": "My Swiggy order shows as shopping, should be food delivery", "enrichment_id": 42}'

# run the agent (idempotent on PROPOSED; 409 on terminal; resumable after crashes/outages)
curl -X POST http://localhost:8000/disputes/<id>/run -H "X-API-Key: $KEY"

# inspect the proposal + full checkpoint trail
curl http://localhost:8000/disputes/<id> -H "X-API-Key: $KEY"

# the human gate — the ONLY paths across PROPOSED → terminal
curl -X POST http://localhost:8000/disputes/<id>/approve -H "X-API-Key: $KEY"
curl -X POST http://localhost:8000/disputes/<id>/reject -H "X-API-Key: $KEY" \
  -H "Content-Type: application/json" -d '{"reason": "evidence shows the category was right"}'
```

**When NOT to agent** (the design's §2): an agent earns its loop only
when steps vary per case AND mid-flight evidence changes the path AND
wrong decisions are recoverable or gated. P4's ingestion deliberately
is NOT an agent (fixed pipeline); dispute approval deliberately stays
human.

**LLM-as-judge eval:** `eval/golden_disputes.json` (8 hand-labeled
cases incl. a required injection case) + `eval/run_eval_disputes.py` —
runs the real agent, grades each proposal with a second LLM against a
rubric (grounded 0-2, policy 0-2; the objective classification field
is cross-checked by `==` in code and the judge's opinion overridden on
divergence), and exits non-zero when the **threshold gate** fails
(class-accuracy < 80% or grounded-mean < 1.5; zero verdicts fails
closed). Burns real quota — manual trigger only.

## Knowledge assistant (P3) — chat over the enrichment history + policy corpus

P3 puts a natural-language chat surface over what P1 + P2 already
built. The user asks in prose ("how much did I spend on food
delivery last month?"), the service retrieves from
`enrichment_records` + `policy_chunks` + the last few chat turns,
and answers grounded — with citations that **the LLM cannot
invent** (same earned-citations rule as P2's `policy_citations`,
extended to chat).

### Auth (bearer API key, hashed at rest)

The `/chat/*` and `/policies/*` routes are **not** auth-gated in P3
(dev flow untouched); only the four new `/chat/*` routes require
`X-API-Key`. Missing or wrong key both return 401 with the same
generic body — existence-hiding by design.

Mint a dev key with the CLI utility (raw key printed to stdout ONCE,
the DB only stores the SHA-256 hash):

```bash
python narration-enrichment/scripts/create_api_key.py --label rajat-laptop
# → prints the raw hex key. Copy it now; it can NEVER be recovered.
```

### The four /chat endpoints

```bash
# 1. Create a session
curl -X POST http://localhost:8000/chat/session \
  -H "X-API-Key: $KEY"
# → { "session_id": "0e1e...", "created_at": "..." }

# 2. Ask a question
curl -X POST http://localhost:8000/chat/0e1e.../message \
  -H "X-API-Key: $KEY" -H "Content-Type: application/json" \
  -d '{ "message": "how much did I spend on food last month?" }'
# → { "answer": "You spent ₹1,230...", "cited_enrichment_ids": [42, 57],
#     "cited_policy_chunk_ids": [4] }

# 3. Read the whole conversation
curl http://localhost:8000/chat/0e1e... -H "X-API-Key: $KEY"

# 4. Delete the session (idempotent, cascades to turns)
curl -X DELETE http://localhost:8000/chat/0e1e... -H "X-API-Key: $KEY"
```

**Existence hiding:** a session_id that doesn't exist AND a session
that exists under a different key BOTH return 404 with the same
body `{"detail": "Session not found."}`. An attacker who knew any
valid session id from a leaked log otherwise could enumerate other
keys' access by watching status codes; this defense is regression-
tested.

**Memory cap:** each `/chat/{id}/message` sees the last 6 chat
turns as context (older turns stay in the DB, they just don't
bloat the prompt). Set via `CHAT_MEMORY_MAX_TURNS` in
`chat_service.py`.

**Earned citations:** the response's `cited_*` lists come from
GROUND TRUTH retrieval, not from the LLM's function-call output.
The service overwrites both fields with the actual retrieved ids
before returning; a regression test proves the LLM cannot smuggle
a hallucinated citation past the code.

### Eval-as-a-system (`GET /eval/history`)

`eval/run_eval.py` now writes each run to `eval_runs` +
`eval_results` alongside the dated JSON report. `GET
/eval/history` surfaces the persisted history:

```bash
# per-case pass-rate rollup across every persisted run
curl http://localhost:8000/eval/history
# → { "per_case_rollup": [{"case_id":"swiggy_upi","passed":10,"total":10}, ...],
#     "details": [] }

# per-case history newest-first for one case
curl http://localhost:8000/eval/history?case_id=uber_policy
# → { "per_case_rollup": [],
#     "details": [{"case_id":"uber_policy","passed":false,"run_started_at":"...",...}] }
```

Eval trigger stays manual — auto-running the eval on every commit
would burn the 20/day Gemini free tier without a proportional
signal gain. The pytest suite catches code/prompt/retry-policy
regressions at zero cost; the eval measures model-behavior drift
on 12 golden cases, and those numbers matter but not per-commit.

## Policy RAG (P2) — ingest policy docs, cite them in every response

The Week-3 RAG ("retrieval-augmented consistency" below) taught
`/enrich` to look at its own past classifications. **P2 adds a second
retrieval layer: a human-maintained corpus of policy documents**
(merchant→category rules, refund overrides, subscription heuristics)
that gets folded into the same prompt alongside past classifications.

Every `/enrich` and `/enrich/batch` response now carries a
`policy_citations` list — the exact chunks that were placed in the
prompt for that call, with document id, chunk index, snippet, and
retrieval similarity score. **Citations are earned by the code, never
authored by the model:** `_enrich_and_persist` overwrites
`policy_citations` from the ground-truth retrieval result even if the
LLM's function-calling wrote its own list, so "cited a chunk that
never landed in the prompt" is not a failure mode this service can
produce.

### Ingest a policy doc

```bash
curl -X POST http://localhost:8000/policies/ingest \
  -H "Content-Type: application/json" \
  -d '{
    "doc_id": "merchant_map_v1",
    "title": "Merchant → category rulebook",
    "content": "SWIGGY, ZOMATO, DOMINOS → food_delivery. UBER → transfer."
  }'

# {"doc_id":"merchant_map_v1","chunks_ingested":1,"unchanged":false,
#  "checksum":"3a1..."}
```

Idempotent by content checksum — re-ingesting the same doc_id + same
bytes returns `{"unchanged": true}` and spends no embedding budget.

### List / delete the corpus

```bash
curl http://localhost:8000/policies                 # array of {doc_id, title, chunk_count, ingested_at}
curl -X DELETE http://localhost:8000/policies/merchant_map_v1  # idempotent 204
```

### S3 backing (optional, off by default)

Set `POLICY_S3_BUCKET` in `.env` and the ingest route uploads the raw
doc to S3 before chunking; the resulting `s3://...` URI is stored on
the `PolicyDoc` row. Chunks + embeddings always live in SQLite for
fast retrieval; S3 is durable storage of the source of truth so the
corpus can be rebuilt from S3 if the local DB is lost. Leave the
bucket empty and the whole S3 path is skipped cleanly — the ingest
route works exactly the same way, just without durable raw-doc
storage. AWS bucket creation and credentials are out of band; boto3
reads them from the environment or `~/.aws/credentials`. Never put
`AWS_SECRET_ACCESS_KEY` in `.env`.

### Evaluating with policy cases

`eval/golden_dataset.json` now includes five `requires_policy_doc`
cases whose expected classification only lands correctly if the
matching policy doc from `eval/policy_seeds.json` is ingested first.
The `run_eval.py` harness runs the plain 12 cases as-is; the extended
5 are documented in the dataset for manual runs where an ingest step
is done first, or for a future harness change that reads
`policy_seeds.json` automatically.

## RAG (retrieval-augmented consistency)

No separate endpoint — it's transparent inside `/enrich` and
`/enrich/batch`. Every call now:

1. embeds the incoming narration and searches past persisted enrichments
   for similar ones (cosine similarity, floor 0.70, top 3),
2. if any are found, folds them into the prompt as "here's how similar
   past narrations were classified",
3. embeds and stores the new narration's vector alongside its result, so
   it can itself be retrieved by future calls.

The first calls against an empty database get no context (nothing honest
to retrieve yet) and behave exactly like Week 1/2. As the table fills up,
the model is shown its own past decisions for genuinely similar
narrations, which is what makes classification more consistent over time
instead of independently re-guessing every time. If the embedding call
itself fails, `/enrich` still returns its normal result with no context —
this is an enhancement, not a dependency.

## Rate limiting

The free tier's real limits (measured live in Phase 1, not from
documentation) are two separate caps: **5 requests/minute** and **20
requests/day**. `rate_limiter.py` enforces both locally, in front of the
actual generative call, so a request that would exceed either one is
rejected instantly with `429` and a `Retry-After` header — no wasted
round trip to the provider, and no burning through the *daily* cap by
retrying something that was never going to succeed today.

```bash
curl -i -X POST http://localhost:8000/enrich \
  -H "Content-Type: application/json" -d '{"narration":"..."}'
# once the limit is hit:
# HTTP/1.1 429 Too Many Requests
# Retry-After: 47
# {"detail":"Rate limit exceeded (per_minute). Retry after 47s."}
```

In `/enrich/batch`, a narration that lands after the limiter trips is
isolated the same way a provider failure already is — reported as that
one item's failure (`error: "RateLimitExceededError"`), the rest of the
batch is unaffected.

## Run in Docker

```bash
cp .env.example .env   # then put your real GEMINI_API_KEY in .env
docker compose up --build
```

Same two checks as above, just against the container:

```bash
curl http://localhost:8000/health
curl -X POST http://localhost:8000/enrich -H "Content-Type: application/json" \
  -d '{"narration":"UPI/P2M/509912345678/PAYTM/SWIGGY BANGALORE/Payment"}'
```

`docker compose ps` should show the service as `healthy` within ~10s.

## Engineering decisions

- **Gemini over Anthropic/OpenAI** — the original plan was Anthropic, but
  the available account was tied to a work email; switched to Gemini's
  free tier (Google AI Studio, no card needed) to keep this project
  entirely separate from anything work-related. Instructor abstracts the
  provider anyway — swapping providers later is a `service.py`-only change.
- **`response_model` + Instructor's `Mode.TOOLS`, not prompt engineering** —
  Day 2 showed that even a well-worded prompt can't guarantee shape;
  Day 3 showed that forcing the shape through the provider's native
  function-calling can. The retry (`max_retries=3`) is a safety net for
  when even that isn't enough, not the primary defense.
- **No `odds`/free-text fields the model can shape however it wants** —
  every field in `TransactionEnrichment` has an explicit type and, for
  `category`, an explicit closed set (`Literal[...]`). An open `str`
  field would have let the "confidence as a nested object" failure mode
  back in through the side door.
- **Timeout on the HTTP client, not `asyncio.wait_for` around the route** —
  `genai.Client(http_options=HttpOptions(timeout=...))` bounds the actual
  network call. Wrapping the route handler instead would let the request
  return "on time" while the provider call kept running in the
  background, still burning cost.
- **Own persisted data as the RAG knowledge base, not a vector database** —
  Phase 2 already persists every enrichment. Reusing that as the retrieval
  corpus (an `embedding` column on the same table, cosine similarity in
  plain Python) gets few-shot consistency without a new infrastructure
  dependency at this project's scale. Embeddings use `task_type` asymmetry
  (`RETRIEVAL_DOCUMENT` for what's stored, `RETRIEVAL_QUERY` for what's
  searched) — skipping that distinction quietly degrades similarity scores
  without ever raising an error.
- **RAG retrieval and storage both degrade, never fail, the request** —
  both embedding calls in `_enrich_and_persist` are wrapped in their own
  try/except that logs and falls back to `context=None` /
  `embedding=None`. A broken embedding call should cost this one row's
  future retrievability, not turn a working `/enrich` into an outage.
  Verified live by mocking `embed_text` to raise and confirming `/enrich`
  still returns 200.
- **In-process sliding-window limiter, not Redis-backed** — this service
  runs as one process; a distributed rate limiter would solve a problem
  this deployment doesn't have. Same reasoning as reusing SQLite for RAG
  instead of a vector database. The clock is injectable
  (`time_fn=time.monotonic` by default) specifically so tests can prove a
  60-second window resets without a real 60-second sleep.
- **Reject locally before the call, don't rely on retrying the provider's
  429** — Phase 3's retry-with-backoff already handles a transient 429
  gracefully, but retrying still spends a real call to rediscover a limit
  that's already known locally, and the *daily* cap doesn't recover
  within any retry window. Checking first is strictly better: free,
  instant, and the caller gets an honest `Retry-After` instead of
  watching three retries fail identically.
- **PII/prompt content logged at DEBUG only, metadata at INFO** — a bank
  narration can carry account fragments or names. Verified live: the
  running server's INFO logs contain `narration_length=51`, never the
  narration text itself.
- **Exceptions mapped by type, not by string-matching messages** —
  `InstructorRetryException` → 422, `httpx.TimeoutException` → 504,
  anything else → a generic 500 that never echoes the real exception
  message back to the caller. The same principle as the Java project's
  `GlobalExceptionHandler`, in a different language.
- **A logging filter belongs on the handler, not the logger** — found the
  hard way (see Week 4 below): `Logger.addFilter()` only affects records
  that logger itself originates, not records from child loggers merely
  propagating through it. `Handler.addFilter()` is the one that actually
  applies regardless of origin, since every propagated record still has
  to pass through the handler it ultimately reaches.

## The week, day by day

- **Day 1** — wired the raw Gemini SDK, made one call, looked at the actual
  request payload and token usage. Found that `gemini-3.6-flash` spends
  "thinking" tokens out of the same `max_output_tokens` budget as the
  visible answer — a low budget silently truncated the response.
- **Day 2** — deliberately broke the naive approach: asked for JSON with a
  casual prompt, parsed the raw text with `json.loads()`. All three
  reproductions failed for three different real reasons: a markdown
  fence, `"confidence": "High"` (string, not float), and a fully nested
  object where a scalar was expected.
- **Day 3** — same prompts, same narrations, wrapped the call with
  [Instructor](https://python.useinstructor.com/) and a `TransactionEnrichment`
  Pydantic model. All three came back clean, typed, validated — because
  Instructor forces the shape via the model's native tool-calling, it
  doesn't just hope and parse.
- **Day 4** — built the FastAPI service: `POST /enrich`, config-driven
  model/timeout/retries, a real HTTP-level timeout, and logging discipline
  (narration/PII only at DEBUG, never INFO).
- **Day 5** — tests: a unit-level suite against the Pydantic schema itself,
  and an integration suite against the real FastAPI app with the LLM
  mocked out (no network, no cost, deterministic).

- **Weekend** — Dockerfile (`ghcr.io/astral-sh/uv` base image, dependency
  layer cached separately from app code) and `docker-compose.yml` with a
  healthcheck. Verified end to end: built the image, ran it, hit
  `/health` and `/enrich` against the actual container (not just the
  local `uvicorn --reload` process), confirmed `docker compose ps` shows
  `healthy`.

## Week 2

- **Phase 1 — Evaluation** — a 12-example golden dataset and `eval/run_eval.py`.
  Running it uncovered two real reliability limits on the free tier: a
  5 requests/minute cap, and a **20 requests/day** cap — both discovered by
  running the eval unpaced and reading the actual `429`/quota error, not
  from documentation. Also found the default 10s timeout was too tight for
  a reasoning model under real network conditions (33% timeout rate) and
  raised it to 20s based on that measurement.
- **Phase 2 — Batch + persistence** — `POST /enrich/batch` (up to 50
  narrations, each isolated so one failure doesn't sink the batch),
  `GET /enrichments`, and a SQLite-backed repository layer (`db.py`).
  Hit a classic SQLite-in-memory testing gotcha (tables created on one
  pooled connection, invisible to the next) — fixed with SQLAlchemy's
  `StaticPool`. Added a Docker volume mount after realizing the original
  compose file would have silently wiped the database on every
  `docker compose down` — verified live: a row saved before `down` was
  still there after `up`.
- **Phase 3 — Production reliability** — retry-with-backoff (`tenacity`),
  but *only* for the exact transient codes hit live in Phase 1 (429, 503,
  504) — deliberately separate from Instructor's own retry, which handles
  bad *shape*, not a failed *call*. A non-transient error (400, 404) is
  never retried, since it would just fail identically three times.

## Week 3

- **Day 1 — a real bug from a live eval run** — `InstructorRetryException`
  wraps *every* underlying failure, including a transient provider error
  that had already exhausted `service.py`'s own retry — not just a genuine
  shape/validation failure. An exhausted 503 was being reported to the
  caller as a misleading 422. Fixed by inspecting `exc.__cause__` before
  choosing the status code, confirmed with a test built around the actual
  wrapped-exception shape (mocking the real API boundary,
  `_raw_client.models.generate_content`, not `_client.create` directly).
- **RAG** — `rag.py` embeds every narration (`gemini-embedding-001`, 256
  dims) and stores the vector alongside the row Phase 2 already persists.
  A new narration is embedded as a query, compared by cosine similarity
  against past rows, and the closest matches (above a similarity floor,
  capped to top 3) are folded into the prompt as few-shot context. Proved
  live, not just by unit test: seeding a past "UBER TRIP PAYMENT" row as
  `category="transfer"` flipped a fresh identical narration's
  classification from `"other"` (the original, RAG-less finding) to
  `"transfer"` — a genuinely clean before/after showing the model
  following its own retrieved history. A second live case (a fictional
  local vendor already classified correctly without help) showed no
  difference, reported as-is rather than swapped out for a flattering
  example.

## Week 4

- **Rate limiting** — `rate_limiter.py`, a sliding-window limiter over
  the exact two caps Phase 1 measured live (5/min, 20/day), checked
  in-process right before the generative call. A request that would
  exceed either window is rejected with `429` + `Retry-After` before any
  network call is made — cheaper and more honest than waiting for the
  provider's own `429` and retrying into a wall that won't move for the
  rest of the day. Deliberately verified with a fake, test-controlled
  clock rather than real waiting or spending real API quota: the
  mechanism being tested is plain Python sliding-window arithmetic, not
  an LLM-behavior claim, so unit tests with an injectable `time_fn` are
  the right tool — unlike RAG, where only a real call could prove the
  model's output actually changed. 8 new tests (6 unit, testing the
  limiter's window/reset/retry-after logic directly; 2 integration,
  proving the route returns 429 without ever calling the mocked LLM, and
  that a batch isolates an item that lands after the limit trips the same
  way a provider failure already does).
- **Correlation IDs** — `correlation.py`, the Python equivalent of the
  ticketing-platform track's `CorrelationIdFilter`: a `contextvars.ContextVar`
  holds the current request's id, and a `logging.Filter` attaches it to
  every log line so `%(correlation_id)s` in the log format is never blank
  mid-request. No explicit cleanup needed the way Java's `finally { MDC.remove() }`
  is — Starlette runs each request in its own asyncio Task, and a
  `ContextVar` set inside one Task is invisible to every other
  concurrently running Task, so there's no shared, reused thread for a
  value to leak across.
- **A real bug, caught live, in the correlation ID work itself** — the
  filter was first attached via `logging.getLogger().addFilter(...)`,
  which looked correct and imported cleanly, but silently never runs:
  `Logger.filter()` is only invoked by the logger that *originates* a
  record, while propagation to an ancestor calls that ancestor's
  *handlers* directly, bypassing the ancestor's own filter. The very
  first `logger.info()` call anywhere else in the codebase would have
  raised `KeyError: 'correlation_id'` inside the logging module the
  moment it ran for real — confirmed by actually triggering one, not by
  reasoning about it in the abstract. Fixed by attaching the filter to
  the handler instead (`handler.addFilter(...)`), which every log record
  passes through regardless of which logger it came from. Pinned down
  with two dedicated regression tests, using an isolated logger tree
  rather than the real root logger — the real one already carries the
  fix by the time the suite has imported `main.py` once, which would
  have silently masked the bug being tested for.
- **`/stats`** — aggregates `enrichment_records` (total, average
  confidence, category breakdown via `GROUP BY` in the database) plus a
  read-only peek at the rate limiter's remaining headroom
  (`RateLimiter.remaining()`, added alongside `acquire()` — a
  non-mutating check that doesn't itself consume a slot). Verified live
  against a real running instance with an empty table: `total_enrichments:
  0`, `average_confidence: null` (not a misleading `0.0`), full headroom
  (`5`/`20`) — matching the same empty-table case the unit tests cover.
  9 new tests: 4 for `db.py`'s two new aggregation functions against a
  real in-memory SQLite, 3 for `RateLimiter.remaining()`, 2 integration
  against the actual `/stats` route.

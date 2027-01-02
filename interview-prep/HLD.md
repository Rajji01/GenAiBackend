# HLD.md — High-Level Design (system design) prep

**Pillar 3a of 4.** Grows each self-walk. See [`README.md`](README.md) for the dual mandate.

Each project phase already produces an HLD artifact (design paper + trade-off table). This
file turns them into **rehearsable whiteboard walkthroughs** — the shape an interviewer draws.

---

## The walkthrough index (each = a 30-min whiteboard answer)

| # | Prompt (how it's asked) | Source paper | Status |
|---|---|---|---|
| H1 | **"Design a RAG system."** | P2_DESIGN + P7_DESIGN | walkthrough drafted below |
| H2 | **"Design an async document-processing pipeline."** | P4_DESIGN | stub — next HLD walk |
| H3 | **"Design an agentic workflow with a human in the loop."** | P6_DESIGN | stub |
| H4 | **"Design a multi-model LLM gateway (routing + fallback + cost)."** | P7_DESIGN | stub |
| H5 | **"Design the cloud footprint (VPC/ECS/RDS/ALB/Secrets)."** | WEEK4_DESIGN (ticketing) | stub |
| H6 | **"Make an LLM app survive production."** (failure modes) | PROD_HARDENING | stub |
| H7 | **"Design a URL shortener (TinyURL)."** | — (classic) · echoes P2 checksum-idempotency, Card 15 ids, cache-aside | ✅ **drafted below (walk 105)** — read-heavy; the key decision kept small |
| H8 | **"Service hit by 10× traffic and failing — stabilize + scale."** | **≈ the whole Hardening arc (P5.5)** + P4 async + P7 fallback | ✅ **drafted below** — MobiKwik signal 2026-10-25 |
| H9 | **"Design an analytics / insights read-path over operational data."** (recurring-payee / subscription detection) | `insights.py` + `GET /insights/recurring` (§3-14 walk) | ✅ **drafted below** |
| H10 | **"Review this booking-microservices system like a Staff Engineer."** (good / weak / breaks-first / change-first) | **`ticketing-platform/ROADMAP.md` §9** — the Phase-1 Architecture Review (2026-11-08) | ✅ **shipped there** — rehearse it as the critique-an-architecture answer; its "breaks first" ranking (thread-pool exhaustion → DB pool → double-firing schedulers → Redis degrade) is the flash-sale lens in interview form |
| H11 | **"Design BookMyShow."** (the Shrayansh/C&C headline question) | = THIS repo, end to end (seat locks → saga → outbox → payment SM → notifications → guards) | ✅ **drafted below (walk 22)** — the answer is a guided tour of shipped code |
| H12 | **"Design event delivery between microservices (messaging queue / event bus)."** | booking `EventBus`/`RedisStreamEventBus` + notification `StreamEventConsumer` (§3-14 walk 20) | ✅ **drafted below** — Shrayansh HLD list's "distributed messaging queue", built + live-drilled locally |

> **H8 is the one to draft first** (MobiKwik Q4). It's the §3-12 Job A question in interview
> form, and ~all of it is already built: **immediate** — load-shed, rate-limit, circuit-break,
> scale-out, cache the hot path; **diagnose** — dashboards (`/stats`, `/ops/ingest`, `/ops/llm`,
> correlation IDs) to find *which* layer (DB pool? token budget? p99?); **structural** — offload
> heavy work to an async queue (P4), autoscale, DB read-replica + connection-pool tune, kill the
> retry storm (whitelist-only + backoff + breaker). Same story = the FDE "it broke at their 3am."
>
> **H7 (URL shortener)** key beats: base62(counter) vs hash+collision-check, a key-gen service,
> read-heavy ⇒ cache + CDN + 301/302, DB choice + sharding, custom alias, analytics, capacity math.

---

## H1 — "Design a RAG system" (the drafted one)

**1. Clarify (always first).** Corpus size? Freshness? Latency budget? Grounding/compliance
requirement? Cost ceiling? → fintech framing: compliance-grade grounding, modest corpus, p95 < Ns.

**2. Core path.** ingest → chunk → embed → store → retrieve → rerank → prompt-weave → generate → cite.

**3. The decisions that signal seniority:**
- **Chunking** — size vs overlap vs semantic; why pure-function chunker (testable). (P2 D2)
- **Store** — SQLite+cosine now (don't overengineer, rule §3-7); pgvector when scale demands (P7). *Say why you DIDN'T reach for a vector DB on day 1.*
- **Hybrid retrieval** — BM25 (exact tokens, survives embed outage) + dense (semantic), **RRF-fused by rank not score**. The exact-token blind spot of pure-dense is the money point. (P7 D2)
- **Grounding** — **earned citations**: code overwrites LLM citations from ground truth. (P2 D5)
- **Eval** — golden set + LLM-as-judge + threshold gate; deploy gated on pass-rate. (P6)

**4. Failure modes** (the part juniors skip): embed endpoint down → hybrid degrades to lexical,
still 200. Retrieval empty → honest "I don't have a policy on that," never hallucinate. Token
spend spike → budget telemetry shouts. (Hardening + P7)

**5. Scale story.** corpus 10×: pgvector + ANN index; QPS 10×: cache embeddings + semantic cache;
cost 10×: route cheap model for easy queries, reserve strong model (P7 routing).

**Trade-off table to draw:** sync-vs-async retrieval, dense-vs-hybrid, SQLite-vs-pgvector,
one-model-vs-routed — each with "I chose X because the requirement was Y."

---

## H7 — "Design a URL shortener" (drafted — §3-14 walk 105; the oldest stub, MobiKwik signal)

*The deceptively-small classic. What's graded: do you know it's a READ-heavy system with one tiny
write decision, and can you keep the write decision from eating the interview.*

**1. Numbers first (30 seconds, sets every choice):** say 100M new URLs/month ≈ 40 writes/s, and
reads 100:1 ≈ 4k reads/s, p99 < 50ms. Storage: 100M × ~500B ≈ 50GB/yr — *one Postgres handles the
data for years; the READ path is the design problem.*

**2. The key decision (the only real write-side question):**
- **base62(counter)** — 7 chars cover 3.5T ids; no collisions BY CONSTRUCTION; needs a counter
  that scales → ranges leased per app node (node takes [N, N+100k) under a lease — the
  scheduler_locks move) or a Snowflake-style id base62'd (Card 15: named, not built day 1).
  Sequential keys leak volume (Card 15's UUID lesson) → mix with a fixed permutation if that
  matters.
- **hash(long_url) truncated** — deterministic (same URL → same code = idempotent shortening,
  the P2 checksum instinct) but truncation collides → check-and-extend loop; and "same URL"
  is per-TENANT business logic anyway (two users shortening the same link usually want separate
  analytics), so the determinism you'd buy is often wrong.
- **Verdict to say:** counter-based, idempotency handled explicitly where wanted (unique index on
  (user, long_url_checksum) — the walk-26/P2 dedup shape), custom aliases = same table, claimed
  first-come via the unique constraint, never a special path.

**3. The read path (where the QPS lives):** `GET /{code}` → cache-aside (code→URL immutable once
written = cache never stale — say WHY this cache needs no invalidation story, the rare luxury) →
DB miss → 404-vs-410 honesty. **301 vs 302 is an ANALYTICS decision, not an HTTP trivia question:**
301 lets browsers skip you forever (cheap, but you're blind); 302/307 keeps every click observable
— pick 302 if analytics is a requirement, and say the cost. CDN/edge for the hot 1% if global.

**4. The parts seniors add unprompted:** rate-limit the WRITE door per key (abuse = spam/phishing
farms — the token-bucket anchor); malware/blocklist check as a pipeline stage (Card 16's
scan-stage move); analytics = **fire-and-forget event to a queue, never inline on the redirect**
(the outbox/202 instinct: the click path must stay microseconds; aggregation is H9's read-path) —
counting clicks synchronously on a 4k RPS hot path is the classic self-DDoS.

**5. Scale story (H22 discipline — trigger per rung):** cache + replicas cover reads for a long
time; shard by CODE (hash prefix) only when one box's write/index ceiling actually arrives; the
ring (#4) for resharding; multi-region = read-local (codes are immutable → embarrassingly
replicable), write-home or ranged counters per region.

**Trap-Q:** *"what if two requests shorten the same URL at the same moment?"* — if dedup is wanted,
the unique constraint decides (one insert wins, the loser READS the winner's row — the H3
PK-race rule: one canonical answer); if dedup isn't wanted, there's no race at all. Either way the
answer is the DATABASE's uniqueness guarantee, never an app-level check-then-insert.

---

## H8 — "Service hit by 10× traffic and failing — stabilize + scale" (drafted, MobiKwik Q4)

This is the **§3-12 Job A question in interview form**, and almost every lever below is already
built in this repo — so the answer is "here's what I did," not theory. Answer in **three phases**,
in order — interviewers want to see you stop the bleeding *before* you redesign.

**0. Clarify first (10 seconds, signals seniority).** "Failing *how* — timeouts, 5xx, OOM, DB
pool exhausted, or an upstream (LLM/provider) choking? Is it uniform or one endpoint? Is it real
users or a retry storm amplifying itself?" The fix depends on the answer; naming that is the point.

**Phase 1 — STABILIZE (minutes, no deploy): protect the core, shed the rest.**
- **Load-shed at the door.** Bounded in-flight counter → overflow returns a microsecond `503 +
  Retry-After`, never a slow death. *(built: `load_shed.py` — cap 8, finally-released on every
  path.)* A fast 503 beats a queue that melts the box (metastable failure).
- **Rate-limit per client** so one caller can't eat the budget. *(built: `rate_limiter.py` sliding
  window.)*
- **Circuit-break the failing dependency.** If the LLM/DB is the choke, OPEN the breaker → instant
  503 instead of piling threads on a dead upstream; HALF_OPEN admits one probe to test recovery.
  *(built: `circuit_breaker.py`, trips only on the transient whitelist.)*
- **Kill the retry storm.** Retries only on 429/503/504 + timeouts, with backoff — never a blanket
  retry (that's what turns 10× into 50×). *(built: the whitelist rule, both tracks.)*
- **Scale out the stateless tier** (more ECS/Fargate tasks behind the ALB) — works precisely
  *because* the API tier holds no session state.
- **Protect writes with idempotency** so client retries during the storm don't double-process.
  *(built: idempotency keys on `/enrich`, replay stored bytes.)*
- The ordering is pinned: **replay → shed → quota(429) → breaker(503)** *(Hardening H4)*.

**Phase 2 — DIAGNOSE (which layer is actually the wall?).** Don't guess — read the dashboards:
- `/stats`, `/ops/ingest`, `/ops/llm` (queue depth, DLQ, **token spend**, p-latencies) +
  **correlation IDs** to trace one failing request end-to-end. *(all built.)*
- Classic walls, in likelihood order: **DB connection pool** exhausted → **token/cost budget**
  blown → **p99 on the sync LLM call** → thread pool → memory. Name the metric that proves each.

**Phase 3 — SCALE STRUCTURALLY (the redesign, once stable).**
- **Offload heavy work to async.** Anything slow/spiky (embeddings, LLM) → 202 + queue + worker
  pool that scales independently; the API stays fast. *(built: P4 API+Worker split, SQS, DLQ,
  recovery sweep, backpressure.)* This is *the* answer to "spiky heavy workload."
- **Cache the hot read path** (+ semantic cache for repeated LLM queries — backlog in `GENAI.md`).
- **DB:** read-replicas for read-heavy load, tune the pool, add the missing index, shard if truly
  needed (don't prematurely — §3-7).
- **Autoscale on the real signal** (queue depth / CPU / in-flight), not vanity metrics.
- **Degrade, don't die:** hybrid retrieval survives an embed outage; a fallback model chain covers
  provider-down. *(built: P7 D2/D4.)* A degraded 200 beats a 500.

**Trade-off to voice:** shedding load = *intentionally* failing some requests to keep the rest
alive and fast — availability-of-the-whole over success-of-every-request. That honesty is the
senior signal.

**FDE bridge:** this is verbatim the "it broke at the customer's 3am" story — same levers, plus
"here's the dashboard and runbook I'd hand their on-call." See `FDE.md`.

---

## H9 — "Design an analytics / insights read-path over operational data" (drafted)

Asked as *"we store transactions/events — now build a feature that tells the user which payees are
**recurring** (subscriptions, rent, salary)."* It tests whether you can build a **read/analytics
path** on top of an **operational (OLTP) store** without either overengineering it or lying about
what the data can support. Mapped 1:1 to `insights.py` + `GET /insights/recurring`.

**1. Clarify first.** What's "recurring" — a count threshold, or true periodicity? Window (all-time
vs last 90d)? Freshness (live vs daily batch is fine)? **Do we even have the fields?** → here the
enrichment table has `merchant` + `created_at` but **no amount column** (by design). So the honest
answer is a **frequency/cadence** signal, *not* a spend signal. Naming that constraint up front is
the senior move — juniors promise "spend insights" the schema can't back.

**2. Where does the aggregation run?** `GROUP BY merchant HAVING count >= N` **in the database**, not
"fetch every row and `Counter()` it in the app." The aggregation belongs where the data lives — it
stays correct at any row count and ships only the grouped result over the wire. *(Same rule as
`get_category_counts`.)* The derived math (mean cadence, the subscription band check) is cheap
per-group Python on the already-small grouped output.

**3. The derived signal, honestly.** `avg_interval_days = span / (n-1)` is the **mean** cadence; the
`likely_subscription` flag fires only when it lands in a weekly/fortnightly/monthly band. **State the
limit:** mean can't tell a clean-monthly payee from a bursty one with the same span — true
periodicity needs the **per-gap vector + its coefficient of variation** (low CoV = regular). That's
the "what I'd build next" beat interviewers wait for.

**4. Read-path vs write-path separation.** This endpoint is **pure read**: no LLM, no rate-limiter,
no breaker, no write. So it's cheap and always-available — it can't fail the way the generative path
can, and it never competes for the write path's quota. Auth-gated because it exposes the customer's
own per-payee history (unlike the anonymous `/stats` rollup).

**5. Scale story (the part that signals seniority).**
- **Reads 10×:** the query is `GROUP BY` on an indexed-able `merchant` + a `created_at` range —
  **add the composite index**; cache the result per customer with a short TTL (insights tolerate
  seconds of staleness).
- **Rows 100×:** stop recomputing on every request — **precompute**. A nightly rollup / **materialized
  view** of `(merchant, month) → count, first, last`, or an incremental counter updated on each
  enrichment write (the ticketing **outbox / read-model** pattern). The API then reads the rollup,
  not the raw events — classic **CQRS read model**.
- **Correctness at scale:** `group_concat(DISTINCT …)` is SQLite-specific; Postgres →
  `string_agg(DISTINCT …)` / `array_agg`. Flag the dialect coupling.
- **Merchant identity:** two spellings = two payees today; real systems add a **merchant-normalization**
  step (canonical-ID map) upstream — its own service, deliberately not bundled here (§3-7).

**Trade-off to draw:** **compute-on-read** (simple, always fresh, cost grows with QPS) **vs
precompute/materialized-view** (fast reads, stale-by-design, extra write-path machinery) — "I chose
compute-on-read because at this row count it's correct and simplest; here's the exact signal
(queue-depth of writes / QPS) that would make me precompute."

**FDE bridge:** this is a "customer asked for X, here's the honest Y the data supports" story — they
want *spend* insight; the schema backs *frequency* insight, and saying so (plus the roadmap to the
richer version) is the trust-building move. See `FDE.md`.

---

## H11 — "Design BookMyShow" (drafted; §3-14 walk 22 — every beat is SHIPPED code in `ticketing-platform/`)

The rare interview luxury: this isn't a rehearsed sketch, it's a tour of a system you built. Say that
early — "let me design it the way I actually built it, and I'll name the file for every box I draw."

**1. Requirements (2 min).** Functional: browse shows → see live seat map → hold seats (bounded time)
→ pay → confirm → notify. Non-functional: **zero oversell** (the one unforgivable), flash-sale spikes
(10k on one show at 10:00:00), payment is slow+flaky third-party, read-heavy (views ≫ bookings).

**2. Service split (3 min)** — one service per consistency boundary, DB-per-service, no cross-schema
JOINs: **inventory** (seats, 8081) / **booking** (saga orchestrator, 8082) / **payment** (gateway
adapter, 8083) / **notification** (consumer, 8084). A catalog service is named-not-built (an unknown
showId = honest empty list — `SeatService` comment).

**3. The heart: zero-oversell seat locking (8 min).** TWO tiers, neither trusted alone
(`HoldService`): tier 1 = Redis `SET hold:<seatId> <holder> NX EX 300` — atomic claim + TTL lease, an
abandoned cart self-frees, no janitor on the happy path; tier 2 = Postgres `@Version` optimistic lock —
even if Redis raced/expired, two UPDATEs on one seat row cannot both commit. Walk the failure cells:
key-without-TTL (seat stranded), TTL-without-reconciliation (Postgres stays HELD → the polling sweep,
`HoldReconciliationService`, because pub/sub expiry events miss during restarts), release-must-check-
holder, confirm deletes the key **afterCommit only** (early delete + commit failure = booking silently
lost — a real caught bug). The seat map read is cache-aside (`AvailabilityCache`, 3s TTL + single-flight
fill lock) — stale grid can never oversell, truth re-enforces at hold time; a stale click = clean 409.

**4. Booking = a saga, not a transaction (7 min)** (`BookingSagaService`): no 2PC across services —
orchestrated steps with compensations: hold seats → authorize payment → confirm seats → capture;
any failure = compensate backwards (release holds, void auth). State machine with named transitions
only; **idempotency at every door** (Idempotency-Key on POST /bookings; payment ops keyed; consumer
dedup) because every arrow retries. Dangling sagas (orchestrator died mid-flight) → recovery sweep
with a DB lease (`scheduler_locks` — one replica per tick, DB clock, fail-closed).

**5. Payment (4 min)** (`payment-service`): Adapter per gateway + Factory + two-phase
authorize→capture (money moves at capture; auth expiry sweep voids stale auths). State machine
refuses illegal transitions — the "no lost money" soul: a captured payment can never be silently
FAILED; refund is the only exit (walk-12's caught bug = the war story).

**6. Events out (4 min)**: confirm writes an **outbox row in the same tx** (dual-write defeated),
poller claims rows `FOR UPDATE SKIP LOCKED` (replicas drain disjoint batches) and publishes through
the `EventBus` interface — HTTP webhook today, Redis Streams consumer-group transport shipped
(H12's ladder), SNS later, callers unchanged. Consumer dedups by event_id (UNIQUE backstop).
At-least-once × idempotent consumer = effectively-once.

**7. The flash-sale front door (4 min)**: filter ladder on POST /bookings — correlation-id →
load-shed (Semaphore cap, microsecond RFC-7807 503 + Retry-After; GETs stay open so users poll) →
per-client rate limit (Redis+Lua token bucket, one budget across replicas, 429 + exact Retry-After,
fail-open with the shed as backstop) → **virtual waiting room (SHIPPED, walk 43)**. Three guards,
three different threats — shed = process survival, bucket = the scalper's loop, waiting room =
sequencing the HONEST crowd (using one for another's job is the junior tell). Breaks-first ranking
if pushed: Tomcat threads → inventory DB pool (read half now cached) → double-firing schedulers
(leased) → Redis degrade (postures defined).

**7b. The waiting-room mechanism (1 min, since it's shipped say HOW):** `POST /waiting-room/enter`
= one atomic Lua call assigning ONE queue number per client (idempotent polling), judged against
`wr:head`; a **leased tick** (the scheduler_locks machinery reused — unleased, N replicas would
multiply the advertised admission rate) bumps head by admit-per-tick = **controlled release, the
backend ingests at ITS pace**; admission mints a TTL'd pass the booking filter checks. A waiting
user costs O(1) Redis ops and zero DB/saga work — the herd becomes a counter. Fail-open (Redis
down ≠ locked door; shed + bucket are backstops). AWS twin = same design over SQS + usage plans +
DynamoDB-TTL (ROADMAP Phase 4) — backend swap, not redesign.

**8. Scale evolution (3 min, close with the roadmap not a rebuild)**: CDN+cache the catalog; the
booking hop goes queue-decoupled (Streams→SQS/Kafka — same EventBus seam); DB read-replicas then
shard inventory BY SHOW (seat rows of one show never split — the @Version lock needs one home;
this is where consistent hashing enters — `dsa/design/ConsistentHashRing.java`); ~~virtual waiting
room at the very front~~ ✅ shipped (§7b) — when demand ≫ seats, 50k people for 2k seats is a
queueing problem, not a throughput problem (honesty > heroics).

**Trap Qs:** "Why not lock seats in the DB only?" (TTL self-expiry + hot-row contention off the DB);
"why not Redis only?" (an eviction/crash un-holds seats — tier 2 is the guarantee); "exactly-once
delivery?" (doesn't exist across a network — effectively-once = at-least-once + idempotent consumer);
"10 seats, 10k clickers?" (that's the waiting room / fairness answer, not a locking answer).

---

## H12 — "Design event delivery between microservices" (drafted; §3-14 walk 20)

**The anchor:** booking-service emits BOOKING_CONFIRMED/FAILED; notification-service (and tomorrow,
analytics) must receive each exactly-once-in-effect. This repo ships the ladder's THREE rungs, so the
whiteboard answer is a guided tour.

**Rung 1 — direct HTTP webhook** (`HttpEventBus`, Week 3): simplest thing that works. Honest costs:
point-to-point (publisher knows the consumer's URL; fan-out = code change), consumer must be UP at
publish time (outbox retries mask it, but every retry re-POSTs), no replay. Right answer at 1 producer ×
1 consumer — say so, don't apologize for it.

**Rung 2 — a log with consumer groups** (`RedisStreamEventBus` + `StreamEventConsumer`, walk 20):
`XADD` appends; a consumer GROUP holds one cursor, so replicas SPLIT work while a second group re-reads
EVERYTHING (fan-out without touching the publisher). Delivered ≠ done: entries sit in the consumer's
PEL until `XACK` after the idempotent write commits — crash between delivery and ack = redelivery, not
loss. Malformed entries → a DLQ *stream*, not a wedged tick. Live-drilled on the local container
(transcript in `REDIS_LAB.html` §drill-3).

**Rung 3 — Kafka/Kinesis**: what Streams does NOT give — replicated commit log (durability beyond
RDB/AOF), partitions (per-key ordering + horizontal consumer scale), long retention (real replay),
ecosystem (connect/schema registry). The senior beat: **the migration plan is the `EventBus`
interface** — rung 3 is a third impl; outbox, consumers, dedup don't change a line.

**The invariant that never changes rung to rung:** at-least-once transport × idempotent consumer
(dedup by `event_id`, UNIQUE-constraint backstop) = effectively-once. Transports are swappable;
THAT equation is the design.

**Whiteboard flow:** requirements (fan-out? replay? ordering? scale) → start at rung 1 and name its
breaking signal → rung 2 with the group/PEL/ack mechanics → rung 3 trigger (retention/throughput/
compliance) → close with the interface-as-migration-plan + the idempotency invariant.

**Trap Qs to expect:** "XACK before or after the DB write?" (after — before = at-most-once);
"two consumers, one group, one event — who gets it?" (exactly one; groups split, not copy);
"Redis restarts — what's lost?" (up to persistence config; name RDB vs AOF honestly).

---

## H13 — "How do you know a deployment is UP?" (drafted; §3-14 walk 38 — the verification ladder)

The question sounds operational but is a DESIGN question: each rung answers a different
question, and conflating them causes real outages. All four rungs are shipped in this repo:

1. **Liveness — "is the process alive?"** `GET /health` returning 200 and nothing else.
   Deliberately checks NOTHING downstream: a liveness probe that queries the DB turns a DB
   blip into a restart storm (the orchestrator kills healthy processes that would have ridden
   it out). *(Anchor: narration `/health`; compose healthcheck polls exactly this.)*
2. **Readiness/ordering — "can it take traffic / can dependents start?"** Shipped TWICE:
   compose `depends_on: condition: service_healthy` (the walk-38 worker waits for the healthy
   API so schema creation has one owner) and, since walk 65, **`GET /health/ready`** — one
   `SELECT 1` against the DB, 503 when it fails. In K8s terms: readiness gates traffic,
   liveness gates restarts — different consequences, never one probe for both.
   **The walk-65 design decision worth saying unprompted:** readiness checks the DB but
   *deliberately NOT the LLM provider*. The DB down ⇒ this instance is useless, pull it from
   rotation. The provider down ⇒ the instance still serves reads/insights/replay/MCP and the
   breaker already degrades the priced paths per-request — wiring a priced, external, flaky
   dependency into readiness turns every provider blip into an orchestrator eviction storm.
   Rule of thumb: readiness lists the dependencies *without which this instance has no reason
   to receive ANY traffic* — nothing more.
3. **Smoke — "is the DEPLOYMENT wired?"** `smoke.sh`: a handful of requests proving the
   routes exist, the DB answers (`/stats`), and **the auth posture survived the deploy**
   (gated routes answer 401 without a key — a misdeployed config that disables auth passes
   liveness and fails THIS). Design constraint that makes it always-runnable: **zero quota,
   zero credentials** — only free surfaces. *(Ticketing twin: `infra/terraform/verify.sh`.)*
4. **Deep verification — "does the FUNCTION work end-to-end?"** one real enrichment, an eval
   run, the kill-the-worker drill — priced and deliberate (quota, state), run at go-live or
   release, never per-deploy-loop. *(Anchors: DEMO.md, eval runners, infra/README drills.)*

**The senior beat:** name what each rung deliberately does NOT check, and what each rung's
false-positive costs (liveness-checking-the-DB = restart storm; smoke-with-credentials = a
smoke that can't run in prod; deep-check-per-deploy = quota bankruptcy + flaky deploys).
**Trap Q:** "why does your smoke test ASSERT a 401?" — because "secure by default survived
the deploy" is a wiring property, and a 200 there is a worse incident than a 500.

---

## H14 — "What do you put on the dashboard?" (golden signals; **shipped as `grafana/ticketing-dashboard.json`, walk 55**)

The trap is listing every metric you have. The answer is a METHOD, then your metrics fall
into place:

**RED per service** (request-driven services — all four ticketing services, the narration API):
- **R**ate — requests/s per route (the saga's POST /bookings is THE one to watch).
- **E**rrors — but SPLIT BY MEANING, not just status class: a 429/503 from the guard ladder is
  the system WORKING (graph it as "refusals"), a 500 is the system failing, and a
  `webhook_state_conflict` is a business anomaly — one "errors" line mixing all three hides
  every incident inside guard noise.
- **D**uration — p99, not mean (H-drill: p99 lives in the retry paths).

**Plus the four queue/async gauges** request metrics can't see (USE-flavored): outbox unpublished
count (lag = delivery stalled), stream PEL size + **DLQ length (the one that pages)**, job-table
DEAD count, oldest-QUEUED age. A system can serve every request beautifully while its async half
silently drowns — request dashboards don't show it.

**Plus the guard states** (this repo's specialty): circuit 0/1/2, in-flight vs cap, cache
hit-rate + kill-switch, waiting-room head/tail gap. These EXPLAIN the RED lines ("errors spiked
because the breaker opened" is a sentence; two unexplained graphs is an investigation).

**The senior beats:** (1) alerts fire on SYMPTOMS (user-visible: error rate, p99, DLQ growth),
dashboards explain with CAUSES (guard states) — alerting on causes pages people for self-healing
events (the RUNBOOK "what self-heals" column IS the don't-alert list); (2) every number must be
scrape-cheap (walk 47's zero-DB rule) or the dashboard loads the system it watches; (3) one
dashboard per USER JOURNEY (the booking saga end-to-end, correlation-id linked), not one per
service — incidents are journey-shaped. *(Anchors: `/metrics`, `/ops/*`, both RUNBOOKs, H13's
ladder.)*

---

## H15 — "Design the home-screen digest / feed endpoint" (drafted — §3-14 walk 54, shipped as `GET /insights/digest`)

The ask behind every bank/social/news app: *one call that fills the home screen.* The shipped
version is the smallest honest rung; the ladder above it is the interview.

**1. When does a composition endpoint EARN its existence (§3-7 probe)?** Not "convenience" —
two concrete wins: (a) N auth'd round-trips → 1 (mobile radio/latency), (b) **one consistent
snapshot** — four separate calls can read four slightly different moments; composed server-side,
all sections see the same instant. If neither applies, it's ceremony.

**2. The three contract rules the shipped version pins:**
- **Caps are part of the API** (`per_section`, clamped 1..20): a digest is a TEASER — every
  section keeps its full-list endpoint; uncapped "digests" become the slow query that kills
  the home screen. Hostile params clamp, never error, never dump (test-pinned).
- **Section order = the source feed's severity ranking** — the digest never re-sorts;
  ordering is each signal's contract (overdue_ratio, rhythm_break_ratio, first_seen).
- **Honesty flags propagate** — the new-payee day-one guard rides into the digest
  (`new_history_before_window`): composition must never launder a guarded-empty feed into a
  confident-empty one. (The generalized rule: aggregators forward their sources' epistemics.)

**3. The scale ladder (say the rungs, defend your rung):**
1. **Compute-on-read** (shipped): 4 pure reads over one table per request. Fine while
   reads/user/day are small and the table is thousands of rows.
2. **Cache the digest** per user with a short TTL (it's a teaser — 60s staleness is free
   quality budget); invalidate on new enrichment writes (walk-21's delete-after-commit shape).
3. **Precompute/materialize** per-payee aggregates (first_seen, count, cadence) on the write
   path — the insights functions become index lookups (H9's materialized-view story).
4. **Fan-out-on-write** (the Twitter-feed answer): write-time append into each user's feed
   store — only when reads ≫ writes and latency SLAs demand it; brings the celebrity/hot-key
   problem with it.

**4. The N+1-shaped probe:** the shipped digest runs four scans of the same table — honest at
this scale, and the named upgrade is ONE shared timeline pass feeding all four signal
functions (they already consume the same `(merchant, created_at)` shape). Saying "I know
where the redundant read is and what the single-pass refactor looks like" beats pretending
four scans are free.

---

## H16 — "Design admission control, end to end" (drafted — §3-14 walk 59; five shipped limiters, one framework)

"Rate limiting" questions are usually asked small and answered small. The senior answer is a
FRAMEWORK: admission control is a LADDER of refusals, and each rung is chosen by **what it
protects, who it refuses, and what it costs to ask**. This repo ships five rungs across two
tracks — recite them as one system:

| Rung | Shipped as | Protects | Refuses | Algorithm & why |
|---|---|---|---|---|
| In-process shed | narration H4 (8), booking `LoadShedFilter` (16) | THE PROCESS (threads/memory) | everyone past the cap, microseconds, 503 | semaphore/counter — must work when everything else is down; the backstop nothing external can take out |
| Per-client budget | booking Redis+Lua bucket; MCP `token_bucket.py` | capacity from ABUSE | the greedy client only (429 + exact Retry-After) | token bucket — honest burst + bounded sustain matches the abuse shape; Redis Lua = one budget across replicas |
| Upstream-quota mirror | narration `rate_limiter.py` (5/min window) | the PROVIDER relationship | callers beyond the hard external quota | sliding window — mirrors the quota's own shape; refusing locally is cheaper than a 429 from the vendor |
| Queue valve | `INGEST_MAX_BACKLOG` 429 | the async pipeline's honesty | new work when the backlog can't be served | bounded queue — an unbounded queue in front of a 5/min worker is a promise you can't keep |
| Sequencer | the waiting room (walk 43) | arrival-order FAIRNESS at demand ≫ capacity | nobody permanently — everyone, in order | counter + leased release — sequencing beats rationing for honest crowds |

**The four questions that pick a rung (the framework to say):**
1. **What breaks if this guard is missing?** (process death / bill / vendor ban / queue lie /
   mob unfairness — different failures, different rungs.)
2. **Who should feel the refusal?** everyone (shed), the abuser (bucket), the newcomer
   (valve), no one permanently (waiting room).
3. **What may the check cost?** the shed must be nanoseconds and in-process; the bucket may
   afford a Redis hop — ORDER follows cost (cheap checks first: correlation → shed → bucket
   → room; narration pins replay → shed → 429 → breaker).
4. **Fail posture?** capacity guards fail OPEN (Redis down ≠ locked door; the shed backstops);
   billing/quota gates fail CLOSED. Posture follows what the thing protects.

**Trap Qs:** "why not one limiter with the union of the rules?" — the rungs differ in state
locality (in-process vs shared), identity (global vs per-client), and posture; merging forces
one choice on all. "Retry-After on which refusals?" — every 429/503 carries it, and the
bucket's is EXACT arithmetic, not a guess. *(Anchors: LLD Card 2, H11 §7, RUNBOOK rows 4–6.)*

---

## H17 — "Design a zero-downtime deploy" (drafted — §3-14 walk 70; every piece shipped)

*"You deploy 3× a day. How does a deploy drop zero requests and lose zero jobs?"* The answer is
a SEQUENCE, and each step exists in this repo:

1. **Migrations run first, and they're backward-compatible.** Flyway `validate` + versioned
   migrations (§3-10): the OLD code must run against the NEW schema during the overlap window —
   so additive-only per deploy (add nullable column now, enforce/drop in a LATER deploy: the
   expand/contract two-step; V3's nullable `failure_reason` is the shape). A migration the old
   code can't live with makes "rolling" a lie.
2. **New replica comes up, but takes traffic only on readiness.** `/health/ready` (walk 65) —
   the LB adds the instance when the DB answers, not when the process starts. Liveness stays
   separate (restart ≠ route).
3. **Old replica drains, never dies mid-work.** SIGTERM → stop claiming, finish in-flight,
   ack, exit (walk 70's `run_forever` drain contract). For the API half: LB stops sending
   (readiness flips / deregistration delay), in-flight requests complete within the grace
   period. **The honesty beat: drain is an optimization, not the correctness story** — a
   SIGKILL at grace-period-end still self-heals (stale-PROCESSING sweep, idempotent consumers,
   at-least-once outbox) — graceful drain just avoids burning retry attempts and latency cliffs
   on ROUTINE deploys. Crash-safety first, drain on top.
4. **Two versions overlap, so everything shared must tolerate both.** The replica-safety work
   IS zero-downtime work: leased sweeps (one janitor per tick), SKIP-LOCKED outbox claims
   (disjoint rows), idempotent consumers (a redelivery landing on the other version), config
   defaults = old behavior (Card 8 — the new version's flags ship OFF).
5. **Verify before declaring done.** smoke.sh against the new deployment (zero-quota, asserts
   the 401 posture survived) — H13's ladder, run at step 5 not step 0.

**Rollback is the same machine backwards:** old image + flags OFF + backward-compatible schema
means rollback = deploy of the previous version, no migration down-scripts in the hot path
(down-migrations on real data are where rollbacks die — expand/contract exists so you never
need one in an emergency).

**Trap Qs:** *"blue-green vs rolling?"* — same five steps, different overlap granularity
(whole-fleet vs per-replica); the schema/drain/idempotency requirements are IDENTICAL, so
build those first and the strategy becomes a dial. *"What about the worker's 30-min job?"* —
grace period must cover the longest unit of work, or the unit must checkpoint (the job row's
status IS the checkpoint); K8s `terminationGracePeriodSeconds` is a contract with your own
job sizes. *(Anchors: `run_forever`/`request_shutdown`, `/health/ready`, Flyway V1→V3,
`scheduler_locks`, smoke.sh, Card 8; Java twin shipped walk 75 — `server.shutdown: graceful`
+ `spring.lifecycle.timeout-per-shutdown-phase: 20s` across all four ticketing services.)*

---

## H18 — "The database is the bottleneck — now what?" (drafted — §3-14 walk 79; the scaling ladder)

The trap is jumping to "shard it". The ladder, cheapest-first, each rung with its own honest
cost — and this repo's position on it stated plainly:

1. **Stop doing the work at all.** Cache the read (AvailabilityCache, semantic cache), dedup
   the write (idempotency keys, in-batch dedup), refuse at the door (the admission ladder).
   Half of "DB scaling" problems are actually unbounded-demand problems — H16 is rung 1 of
   THIS ladder too.
2. **Buy headroom on one box.** Indexes for the queries you actually run (every exposed sort/
   filter column is an index commitment — Card 13), connection POOL sizing (the pool empties
   before the DB dies — §9's breaks-first chain), slow-query triage. Boring, usually years of
   runway.
3. **Read replicas.** Scales READS only, introduces replication LAG — so the senior beat is
   read-your-own-writes: the user who just booked must see their booking → route
   their next read to the primary (session pinning) or accept staleness per-endpoint
   (the insights feeds tolerate seconds; the saga status does NOT).
4. **Partition within one DB** (by time or key): old enrichments/eval runs age out of the hot
   working set; the table everyone fears is usually 90% cold rows.
5. **Shard across DBs — the last rung, never the first.** Pick the shard key by the
   TRANSACTION boundary, not the biggest table: ticketing shards BY SHOW (every seat-lock,
   hold, booking for one show lands on one shard — the two-tier lock still works unchanged);
   narration shards BY CUSTOMER (which the instance-per-customer model already does at the
   deployment layer — S5's honesty IS a sharding answer). Costs to say unprompted:
   cross-shard queries become fan-outs (the insights digest would need scatter-gather),
   cross-shard transactions need sagas (which is why the saga discipline PRECEDES the shard),
   and resharding without downtime needs consistent hashing (DSA #4's ring — vnodes move
   1/N keys, modulo moves ~all).
6. **The hot-ROW problem shards can't fix:** one flash-sale show is ONE row's @Version
   contention no matter how many shards exist. The fixes are different machinery: the
   waiting room (sequence the demand), hold-TTL (bound the lock), or split the row itself
   (seat-level rows — which this schema already has; the SHOW aggregate is derived, not locked).

**Trap Q:** *"why not just use DynamoDB/Cassandra?"* — you trade transactions + ad-hoc queries
for partition-scale; this system's correctness story is BUILT on DB transactions (outbox in
the same tx, CAS claims, @Version) — rewrite the correctness story or keep the relational core
and walk this ladder. *(Anchors: AvailabilityCache, idempotency keys, Card 13, scheduler_locks,
H11 §scale, ConsistentHashRing.java, S5 tenancy.)*

---

## H19 — "Design the front door" (drafted — §3-14 walk 85; the API-gateway question)

*"N services, one public entry — what sits in front?"* The answer is a RESPONSIBILITY SPLIT,
not a product name. What belongs AT the gateway vs IN the service, with this repo's shipped
positions:

**At the gateway (cross-cutting, identical for every service):** TLS termination (SECURITY.md
honestly points here), routing/path mapping (the React dev-proxy IS a gateway stand-in —
zero CORS changes to services, one origin for the browser), coarse volumetric protection
(WAF/IP-level — the stuff that never needs business context), and request-id minting when
absent.

**In the service (needs business context — this repo deliberately keeps these here):**
- **AuthN that means something**: the narration key resolves to an OWNER (sessions, disputes,
  audit) — a gateway can check a key EXISTS, only the service knows what it owns.
- **Admission control that knows cost**: the H16 ladder lives in the services because each
  rung prices a different resource (LLM quota, saga work, Redis state) — a gateway rate limit
  is one blunt rung, not the ladder.
- **Correlation propagation**: the gateway can mint the id; only services can carry it across
  outbox/queue/scheduled boundaries (the MDC fix).

**The senior beats:** (1) **the gateway is a single point of failure AND of deploy** — its
config changes need the same rigor as code (a bad route rule is a total outage; this is why
"put everything in the gateway" loses); (2) **don't duplicate the check** — if the service
must re-verify anyway (zero-trust), the gateway's copy is latency + drift, keep it coarse;
(3) **BFF variant**: one gateway per CLIENT SHAPE (web/mobile) when response shaping diverges —
named, not needed here (one client); (4) the evolution: dev-proxy → ALB path-routing (WEEK4's
shipped Terraform) → managed gateway (quotas/keys at the edge — MCP's token bucket would
MIRROR there, same two-tier shape as the 429 valve mirroring Gemini's quota).

**Trap Q:** *"why not put the waiting room in the gateway?"* — the queue position is BUSINESS
state (one number per client, Lua-atomic, TTL'd pass) and admission rate is a capacity
decision made next to the thing it protects; the gateway can HOST the redirect, but the
sequencer owns the state. *(Anchors: frontend/vite proxy, filter ladder @Order 1–4, ALB
Terraform, SECURITY.md §7, H16.)*

---

## HLD estimation drills (backlog — build one per walk)
- ~~"**10k enrichments/day → token cost/month → which model where?**"~~ ✅ drafted below (walk 30).
- ~~"**p99 latency budget** for the sync `/enrich` path — where does it go?"~~ ✅ drafted below (walk 30).
- ~~"**Queue depth math**"~~ ✅ drafted below (walk 27).

### Drill: queue-depth math (drafted — P4 shapes + this repo's streams)

*"An ingest spike drops 100k docs on the queue. Workers process ~2 docs/s each, 4 workers. When does
it drain, and what do you watch?"*

**The only formula:** `drain_time = backlog / (consumers × per-consumer throughput − arrival rate)`.
Here: 100k / (4 × 2/s) = 12,500s ≈ **3.5 hours** if nothing else arrives; with a steady 3 docs/s
still arriving, the denominator is 8−3=5/s → 20,000s ≈ 5.5h. **If arrival ≥ service rate, depth
grows without bound — no queue size fixes a throughput deficit** (the queue buys you TIME, not
capacity; say that sentence).

**Second-order beats that separate seniors:**
- **Visibility timeout vs processing time** (P4: 900s vs ~minutes/doc): too low = the same doc
  processed twice while still in flight — your effective throughput DROPS as you overload (the
  metastable shape). Watch redelivery rate, not just depth.
- **DLQ rate as a subtraction:** 1% poison at 100k = 1,000 DLQ entries — fine for the drain math,
  but the DLQ's XLEN/depth is the human-paging signal (walk 24's rule), so state its expected size
  up front or the on-call thinks the system is dying.
- **What "oldest message age" gives that depth doesn't:** a depth of 10k could be a fast-moving
  river or a stuck pond; age-of-oldest (the `/ops/ingest` oldest-QUEUED metric) distinguishes them
  in one number.
- **Scaling answer:** consumers scale until the DOWNSTREAM saturates (DB pool, provider quota —
  narration's 5rpm cap means worker count was never the lever there; the LLM quota was). Name the
  real bottleneck before adding workers.

### Drill: p99 latency budget for the sync `/enrich` path (drafted — walk 30)

*"Your `/enrich` p50 is ~2s but p99 is ~18s. Where does the time go, and what do you fix first?"*

**Step 1 — write the pipeline down with honest per-stage costs** (this repo's actual order):

| Stage (in order) | Typical cost | p99 contribution |
|---|---|---|
| idempotent-replay check / load-shed / limiter / breaker | µs (in-process) | ~0 — the ladder is free by design |
| normalize + PII regex | µs | ~0 |
| embed call (cache key + retrieval) | ~300–500ms network | small, bounded |
| semantic-cache lookup (cosine over rows) | ms | ~0 — and a HIT ends the request here |
| retrieval (two in-process searches) | ms | ~0 |
| **LLM generate** | 1–15s (reasoning model, thinking tokens) | **the elephant** |
| DB commit | ms | ~0 |

**Step 2 — say the tail truth: p99 lives in the RETRY paths.** One clean LLM call is seconds;
the 20s timeout × tenacity's 3 attempts means a flaky period produces ~40–60s worst cases — the
p99 isn't a slower copy of the p50 path, it's a *different* path (timeouts + backoff). Repo
evidence: the 10s timeout was measured live at a **33% timeout rate** and raised to 20s on data
(`config.py` comment) — budget from measurements, never vibes.

**Step 3 — fixes ranked by what they buy the tail:**
1. **Cache/dedup hits bypass the elephant** — every semantic-cache hit turns an 18s worst case
   into ~500ms (embed + lookup). Tail improvement = hit-rate × (p99 − cache-path).
2. **Fail fast beats waiting fast:** an OPEN breaker answers in µs with Retry-After — during an
   outage p99 of *answered* requests collapses because the ladder refuses before the elephant.
   (Distinguish "p99 of accepted" vs "p99 of all" out loud — refusals are microseconds.)
3. **Retry budget is a latency knob, not just a reliability knob** — cutting attempts 3→2 cuts
   the worst case by a full timeout; only correct paired with the breaker catching real outages.
4. **Streaming** fixes *perceived* latency (TTFT) — total time unchanged; say it honestly.
5. If the SLA still can't hold: move it off the sync path entirely — P4's 202 + job-row shape.

### Drill: 10k enrichments/day → token cost/month → which model where? (drafted — walk 30)

*"Estimate the monthly LLM bill for 10k enrichments/day, and defend a model-routing split."*

**Step 1 — count ONE request's tokens** (structure, not memorized pricing): prompt ≈ system
contract (~200) + narration (~50) + RAG chunks (k×~150 ≈ 500) + schema/instructions (~50) ≈
**800 in**; structured JSON out ≈ **150 out**.

**Step 2 — scale and multiply** (illustrative flash-class rates — pull live rates from the
provider's price page; the METHOD is the answer, the digits move):
`10k/day → 8M in + 1.5M out per day`. At ~$0.10/M in and ~$0.40/M out:
`$0.80 + $0.60 = $1.40/day ≈ $42/month`. Then say the sentence: **output tokens cost ~4× input,
so a chatty prompt is cheap but a chatty RESPONSE is expensive — tight output contracts are a
cost control, not just a parsing aid.**

**Step 3 — levers, each with its arithmetic:**
- **Dedup + semantic cache at 30% hit-rate:** bill × 0.7 → ~$29/month, zero quality loss on true
  hits (this repo: in-batch dedup + `semantic_cache.py`, hit-rate measured on `/ops/cache`).
- **RAG diet:** k halved → prompt 800→550 → input cost ~×0.69; only after recall@k says it's safe.
- **Routing:** extraction/classification on a flash-class model, only genuinely hard surfaces on
  a bigger one (5–10× rate difference per routed call) — and a downgrade ships ONLY with an eval
  score holding (never vibes). `model_router.py` is exactly this knob.
- **The measurement beat that closes it:** the estimate is a tripwire, not a bill — real tokens
  per call live in `telemetry.py`/`/ops/llm`, and the budget line SHOUTS rather than blocks
  because the estimate undercounts by construction. Estimate to plan; meter to charge.

---

## H20 — "Design a payments flow that never double-charges" (drafted — §3-14 walk 90; the Shrayansh "idempotent payments" item)

*The question behind the question: the network is allowed to lie (timeouts, retries, duplicate
webhooks, crashed processes), and money must still move exactly once. The answer is a LADDER of
idempotency, one rung per place a duplicate can be born — every rung shipped in this repo.*

**Step 0 — say the premise:** exactly-once DELIVERY doesn't exist; exactly-once EFFECT is built.
A client that timed out doesn't know if the charge happened — so it WILL retry, and the system
must make the retry safe rather than rare.

**The five places a duplicate is born, and the shipped rung for each:**
1. **Client retries the API call** → an **Idempotency-Key** the CLIENT mints (only the retrier
   knows "this is the same attempt"): replay returns the stored first answer byte-for-byte
   (H3 `/enrich` Stripe contract; booking's `Idempotency-Key` header). Key reuse with a
   DIFFERENT body = 422 — a key names an attempt, not a customer. Only terminal successes
   stored; a PK race means one winner's row.
2. **The saga retries the service hop** → the payment row itself is keyed by booking attempt and
   the **state machine refuses re-execution**: `AUTHORIZED → AUTHORIZED` is a no-op by named
   transition, not an accident (`Payment` guards; walk-12's lesson that guard ORDER is law).
3. **The process crashes between "charged at gateway" and "recorded locally"** → two-phase
   auth/capture + the **recovery sweep** resolves dangling sagas from the row's state, and the
   **gateway-ledger reconciliation** (walk 27) catches what the crash hid: MISSING_AT_GATEWAY /
   UNRECORDED_LOCALLY / ORPHAN — **report, never auto-fix** (a machine that "fixes" money
   contradictions is how you lose the audit).
4. **The gateway redelivers the webhook** → dedup by **event_id ledger** (walk 34) BEFORE the
   state machine, so a redelivery can never be misread as a contradiction; authentic-but-stale
   events ack generously (non-2xx = redelivered forever); `unknown_ref` stays retryable because
   the webhook can race your own commit.
5. **The async consumer re-reads the event** → outbox + at-least-once + **idempotent consumer**
   (notification's event_id PK; XACK only after commit) — LLD Card 7's whole ladder.

**The one-sentence spine:** *"every boundary that can duplicate gets its own idempotency rung,
and every rung's key is minted by the only party that knows two messages are the same attempt."*

**Scale beats:** idempotency keys need a store with a uniqueness guarantee + TTL (Stripe's 24h —
walk 52 shipped exactly that semantics); shard payments by the TRANSACTION boundary (H18) so a
key's uniqueness check never crosses shards; reconciliation is a daily batch, not a hot path.

**Trap-Q:** *"why not distributed transactions / 2PC with the gateway?"* — the gateway doesn't
offer you a prepare phase; you don't get to 2PC with the outside world. The outside world gives
you retries + webhooks + a ledger API, so the design is saga + idempotency + reconciliation —
which is also the honest answer for any third party (same shape as the LLM provider).

---

## H21 — "Design a webhook DELIVERY system" (drafted — §3-14 walk 95; the sender-side twin of LLD Card 5)

*Walk 26 built the RECEIVER (verify, dedup, ack generously). This is the other chair: you're
Stripe/the gateway, delivering events to thousands of flaky customer endpoints. The repo has
already shipped the spine once at small scale — booking's outbox → `HttpEventBus` → notification
IS a webhook delivery system with one subscriber — so the answer is "scale the shipped shape."*

**Step 1 — birth of an event: the outbox.** The event row commits in the SAME transaction as the
state change (dual-write defeated at the source); a publisher drains it. At scale the shipped
upgrades apply verbatim: SKIP-LOCKED claims for multi-replica drain (walk 15), bounded batches,
publish-then-stamp so a crash re-sends rather than loses (at-least-once is the contract — the
RECEIVER dedups, which is why Card 5 and H20 rung 4 exist).

**Step 2 — the delivery attempt.** Sign every payload: `hex(HMAC-SHA256(secret, ts.body))` + a
timestamp (the walk-26 verifier is the exact counterpart); include an `event_id` (their dedup
key) and a monotonic `created_at`. Bounded connect/read timeouts — a slow endpoint must cost a
worker seconds, not minutes.

**Step 3 — failure is the normal case.** Per-ENDPOINT retry state, not per-event: exponential
backoff with jitter (seconds → hours over ~3 days, Stripe's published shape); after the budget,
the event parks in a per-endpoint DLQ with a visible count + reason (park-after-N, walk 24's
XPENDING counter at internet scale). **The isolation rule:** one dead endpoint must never eat
the fleet's throughput — per-endpoint queues/tokens (the token-bucket per-key isolation rule),
and a circuit per endpoint so a 404-ing consumer stops consuming workers.

**Step 4 — ordering honesty.** Promise per-OBJECT ordering at most, and even that costs a
per-key serial queue; global ordering across endpoints is a lie nobody needs. Most real
providers promise NONE and give you `created_at` — say that, then show the receiver-side fix
you already shipped (state machine refuses stale transitions; contradictions logged, never
force-applied).

**Step 5 — the operator surface.** Per-endpoint health (success rate, p99, DLQ depth), a
customer-visible redelivery button (walk-35's retry lever with the same attempts-reset
reasoning), and auto-DISABLE after days of failure with an email — a webhook system without
endpoint lifecycle management DDoSes dead URLs forever.

**Scale math beat:** 10k endpoints × 10 events/min = ~1.7k deliveries/sec nominal; one 30s-timeout
endpoint at concurrency 1 strands 1 worker — THE reason sizing is per-endpoint concurrency × 
timeout, not average RPS (Little's law on the slowest tail).

**Trap-Q:** *"exactly-once delivery?"* — doesn't exist over HTTP; sign + event_id + receiver
dedup = exactly-once EFFECT, and both chairs of that contract are shipped in this repo (outbox
sender, walk-26/34 receiver). The follow-up "why not just let them poll?" → webhooks are a
latency/cost optimization over polling, so serious providers ship BOTH (events API = the
reconciliation ledger of walk 27 — the poll IS the audit path).

---

## H22 — "Take it from 0 to 1M users" (drafted — §3-14 walk 100; the Shrayansh scale-story, told as THIS repo's ladder)

*The question is never really "do you know the 1M-user architecture" — it's "do you know WHEN
each piece earns its place." So answer it as a ladder where every rung has a TRIGGER (the symptom
that justifies it) and a COST (what you now have to operate). Rungs 1–6 are shipped in this repo;
7–8 are named with their triggers. Reciting rung 8 for a rung-2 problem is the fail.*

**Rung 1 — one box, boring and correct (0 → ~1k users).** Compose, one API + one worker, SQLite/
one Postgres. What MUST be right already, because retrofitting it is 10× the cost: idempotency
keys, state machines, auth posture, correlation ids, PII at the door. *Trigger to move: p95
climbs with CPU pegged, or deploys drop requests.*

**Rung 2 — stateless replicas behind a front door (~1k → 50k).** The H19 gateway + N identical
API pods, readiness-gated (walk 65) + graceful drain (walk 70/75) so scale-out/deploys are
invisible. **The rung's REAL work is confessing in-process state** — rate windows, breakers,
cache counters are per-replica lies now; the shipped answer is the Redis move (per-client bucket
via Lua, walk-R) and the RUNBOOK's known-limits list naming the rest. *Trigger: one DB, many
app pods, DB CPU fine.*

**Rung 3 — shared fast state + caching (50k → 200k).** Redis for the cross-replica referee
(seat leases, rate limits) + cache-aside with single-flight + delete-after-commit (walk 21) on
the read-heavy endpoints. Say the stampede defense BEFORE being asked — a cache that expires
under load without single-flight is a self-inflicted thundering herd. *Trigger: read QPS ≫ write
QPS and the DB is doing the same SELECT 1000×/s.*

**Rung 4 — decouple the slow/expensive work (200k → 500k).** Everything priced or slow goes
behind 202 + job rows + a queue (P4): the user-facing p99 stops depending on the slowest
dependency, backpressure becomes a 429 valve instead of a timeout cascade, and failures become
STATES (FAILED/DEAD + retry lever) instead of lost requests. *Trigger: p99 is owned by a third
party (LLM/gateway), or spikes outlive the burst.*

**Rung 5 — the DB ladder (H18, in order).** Stop-doing-the-work (dedup/cache hits) → one-box
headroom → read replicas (+ read-your-own-writes honesty) → partition → shard by the TRANSACTION
boundary (show/customer) with the ring (#4) for resharding. *Trigger per rung lives in H18 —
never jump rungs; each rung is an operational tax.*

**Rung 6 — protect the front door under crowds (500k → 1M).** The admission ladder (H16): shed
(process survival) → per-client bucket (abuse) → quota mirror (upstream caps) → queue valve →
**waiting room for the honest crowd** (walk 43 — sequencing beats rationing when demand is real;
the hot-ROW problem no shard fixes). Plus the observability that makes 1M operable at all: RED
split refusals-vs-failures (H14), golden signals per journey, runbooks as artifacts.

**Rung 7 — named, not built (§3-7):** multi-region (active-passive first; data-residency and
latency are the triggers, not vanity), CDN for static + cacheable GETs, search/analytics offload
(CQRS/materialized views — H15's ladder), cell-based isolation when blast radius must shrink.

**The two sentences that make it senior:** (1) *"every rung is pulled by a measured symptom, not
pushed by a diagram — the repo's own history IS this ladder, in commit order."* (2) *"the things
you can't retrofit cheaply — idempotency, state machines, correlation — were rung-1 decisions;
scale work is rearranging WHERE code runs, correctness work is deciding WHAT'S true, and the
second one doesn't wait."*

**Trap-Q:** *"why not microservices from day 1 / Kafka from day 1?"* — a distributed system you
don't need is pure operational tax (the ticketing split exists because consistency BOUNDARIES
differ — seats vs payments; that's the only honest reason to cut a service). The EventBus seam
(H12) is the hedge: the interface ships day 1, the Kafka bill waits for the trigger.

---

## H23 — "Design a distributed cache" (drafted — §3-14 walk 111; the Shrayansh "distributed caching" item)

*Two different interviews hide under this title — answer the clarifying question FIRST: "design a
cache SERVICE (build mini-Redis)" or "design CACHING for a system (use one well)"? Most loops mean
the second; the repo has shipped both halves' hard parts.*

**Half A — the caching LAYER (use it well — mostly shipped):**
1. **Pattern:** cache-aside (Card 4's menu; aside wins when you must survive the cache dying).
   TTL + jitter so a deploy's worth of keys doesn't expire as one herd (walk 21's ≤500ms jitter).
2. **Stampede:** single-flight per key (the SETNX fill-lock, its OWN TTL = the crashed-rebuilder
   story) — one rebuilder, losers wait briefly then fall through to the DB; **Redis-error → skip
   waiting, straight to DB** (degraded mode must not ADD latency).
3. **Invalidation:** delete-after-COMMIT (TransactionSynchronization — the walk-21 rule: delete
   inside the tx and a rollback leaves the cache wrong; delete before commit and a racing read
   re-fills stale). Named residue: the load-old→delete→SET-stale race, TTL-bounded, versioned-CAS
   declined (§3-7). The LUXURY case to recognize out loud: immutable values (H7's code→URL) need
   NO invalidation story.
4. **What NOT to cache:** anything whose staleness budget is zero (seat truth — the DB's
   `@Version` is the law; cache only the VIEW of it) and anything cheaper to compute than to
   fetch (the semantic cache's 0.985 bar is this rule priced in embeddings).

**Half B — the cache SERVICE (mini-Redis, the build-it interview):**
1. **Node:** hash map + an eviction policy that is literally DSA #1 (LRU: map + DLL, O(1)) or an
   approximation (sampled-LRU à la Redis — cheaper metadata, say the trade); TTL via lazy
   expiry-on-read + a periodic sweep (EXACTLY the P4 pattern: lazy check = correctness, sweep =
   bounds the garbage).
2. **Sharding:** client-side consistent hashing — the ring (DSA #4) with vnodes; adding node D
   moves only D's keys (10.9% vs modulo's 74.8%, measured in the repo's own run). Hot-KEY
   problem shards can't fix (one celebrity key) → replicate that key N ways + spread reads, or
   front it with a tiny in-process cache — the H18 hot-row beat, cache edition.
3. **Replication honesty:** async replica per shard = fast but a failover can serve stale or
   lose recent writes — FOR A CACHE say the magic sentence: *"the DB is the source of truth, so
   cache failover correctness = just a cold start, not data loss — which is WHY this design is
   acceptable here and unacceptable for the ledger."* Cold-start thundering herd on failover →
   warm-up + the single-flight from Half A.
4. **The client is half the system:** connection pooling, timeouts tighter than the DB's (a
   slow cache is worse than no cache), fail-OPEN posture (walk-R's rate-limiter rule: Redis
   down ≠ locked door), and metrics per op (hit/miss/latency — the H14 explaining layer).

**Trap-Q:** *"why not cache in each app process and skip the network hop?"* — per-replica caches
multiply staleness by N and can't be invalidated coherently (the in-process-state confession,
H22 rung 2); the honest hybrid is a SMALL L1 in-process for immutable/hot keys over the shared
L2 — and every L1 you add must re-justify its invalidation story.

---

## H24 — "Design typeahead / autocomplete" (drafted — §3-14 walk 117)

*The classic that LOOKS like a trie question and is actually a precompute-vs-query-time question.
The one-sentence frame to open with: "a keystroke gives you ~100ms and arrives at brutal QPS —
so NOTHING interesting may happen at query time; the design is where the ranking work moved."*

**1. Numbers first:** every keystroke is a query — 10M DAU × 20 searches × ~5 keystrokes ≈
10k–100k QPS, p99 well under 100ms (feels-instant budget), result = top-5/10 suggestions. Writes
(new/trending queries) are comparatively tiny and tolerate minutes of lag. Classic read-heavy +
staleness-tolerant ⇒ precompute + cache everything.

**2. The core move — precompute top-K per prefix:** conceptually a trie where each node stores
its own top-K (not just children); practically, most systems flatten it: a KV store mapping
`prefix → [top-K suggestions]` for prefixes up to length ~6–8, beyond which the candidate set is
tiny anyway. Query time = ONE key lookup (the H23 cache service IS the serving tier). Say the
trade honestly: storing top-K at every node multiplies storage (each query appears under every
one of its prefixes) — that's the price of O(1) reads, and it's the right trade at this QPS
(the H15 fan-out-on-write instinct: pay at write time, serve reads free).

**3. The ranking pipeline (where "trending" comes from):** click/search logs → stream aggregation
(count-min sketch or windowed counts — the Bloom/#5 family: approximate is FINE for ranking) →
periodic batch rebuilds the prefix→top-K tables (hourly/daily) + a small real-time delta layer
for genuinely bursty terms. **The freshness honesty:** suggestions lag by design; a breaking-news
term needs the delta path, not a faster batch. (Lambda-shape: batch for truth, stream for
recency — name it, don't over-build it.)

**4. Serving tier:** prefix tables sharded by prefix (consistent hashing — the ring; hot
prefixes like "a" are the hot-KEY problem → replicate those keys + L1 in-process for the top
few hundred prefixes, exactly H23's trap-answer); personalization/locale as a RERANK of the
cached top-K at the edge (never a per-user table — storage explodes), the two-stage
retrieve-then-rerank shape GenAI uses for RAG.

**5. The parts seniors add:** debounce/cancel on the client (stale responses out-of-order — a
keystroke's response must carry its prefix so the client drops late answers: the correlation-id
instinct); filtering (blocklist at WRITE time, not per query); A/B of ranking = eval-gated
(the two-gate rule — ranking changes ship behind measured gates, never vibes).

**Trap-Q:** *"why not just `SELECT ... WHERE query LIKE 'pre%' ORDER BY freq LIMIT 5`?"* — a
B-tree range scan + sort per KEYSTROKE at 100k QPS melts the DB (and LIKE can't rank by anything
you didn't index); it's the right rung-1 answer for an admin tool at 10 QPS though — say the
scale at which the answer flips (the H22 trigger discipline).

## H25 — "Design monitoring for an ML/LLM system in production" (drafted — walk 123, cloud-port)

> *Your LLM app is live at a customer. The model is a vendor API, outputs are probabilistic,
> and "all tests green" means nothing about today's quality. What do you monitor, and how do
> you know quality moved BEFORE the customer tells you?*

The answer is a **five-layer pyramid** — each layer catches what the one below structurally
cannot, and every layer here maps to a shipped module:

1. **System health** (is it up / fast / within budget) — `llm_calls` telemetry rows per wire
   attempt (surface/model/latency/outcome/tokens/est-cost), `/ops/llm` p50/p95 + outcome
   counts, the observe-and-shout daily budget, breaker state, `/ops/ingest` queue depth +
   DLQ. Catches: outages, latency regressions, retry storms, spend spikes.
   **Cannot catch:** a model confidently returning worse answers at normal latency.
2. **Change traceability** (what did WE change) — prompt versions stamped per row (walk 122:
   content-derived, impossible to forget) + per-surface model names in telemetry. Catches:
   "quality moved — did a prompt/model deploy coincide?" in one query.
   **Cannot catch:** changes nobody made deliberately (vendor silently updates the model).
3. **Prediction drift** (did the OUTPUT DISTRIBUTION move) — `/ops/drift` (walk 123): PSI of
   the last-24h category mix vs the preceding 7-day baseline, standard thresholds
   (0.1/0.25), per-category contributions sorted by blame, verdict None below min-rows
   (insufficient evidence ≠ stable). Catches: silent vendor model updates, traffic-mix
   shifts, prompt regressions that slipped through — WITHOUT ground-truth labels.
   **Cannot catch:** a shift that keeps the distribution intact (wrong answers in the same
   proportions); direction (drift says "moved", not "worse").
4. **Counterfactual quality** (is the ALTERNATIVE better/worse) — shadow mode (walk 121):
   candidate on live traffic, agreement + confidence delta, `/ops/shadow`. Catches: the
   rollout question, and doubles as a drift second-opinion (old model as its own shadow).
5. **Judged quality** (is it actually RIGHT) — eval harnesses with exit-1 gates + LLM-as-
   judge (faithfulness/dispute) with calibration (judge divergence logged). The only layer
   that knows direction — and the priciest, so it runs deliberately (releases, drift alarms),
   never per-request.

**Layer 3 has two halves (walk 133 completed it):** the PSI monitor watches the OUTPUTS (what
the model said); `/ops/drift/input` watches the INPUTS — the narration-embedding centroid vs
the baseline centroid, judged as a **z-score against the baseline's own day-to-day wobble**
(the self-calibration answer to "every centroid threshold needs corpus tuning": don't invent a
distance constant, measure the corpus's natural variance and count standard deviations). The
pair is a DIAGNOSIS, not just two alarms: input-major + output-stable = upstream data changed
(new format, new segment — go look at the data); output-major + input-stable = the MODEL's
behavior changed (check prompt_version/model/provider). Both halves zero-label, zero-quota.
The honesty edge: a zero-variance baseline (replayed batches, mock vectors) CANNOT
self-calibrate — distance reported, verdict None, never a manufactured "major".

**The interview close:** metrics layers 1–3 are cheap and always-on; 4–5 are priced and
triggered. An alert flows DOWN the pyramid: drift fires → check layer 2 (did we deploy?) →
layer 1 (provider incident?) → run layer 5 on the window to learn direction → layer 4 to
pick the fix. At scale, swap Python-aggregation `/ops/*` for Prometheus/OTel + Grafana —
same signals, different plumbing. (Local note: H14's dashboard answer is the *what-to-show*
half; this is the *how-do-you-know-quality-moved* half — the two chain in an interview.)

## H26 — "Design a backfill / reprocessing system" (drafted — §3-14 walk 128)

**Where it comes from:** every derived-data system eventually has a hole — rows written while a
dependency was down (our embed outage → `embedding=None`), a bug that wrote garbage for a week, a
new column that must be computed for history (walk 125's `prompt_version` NULLs), a model/chunker
upgrade that makes every old derivative stale. "Backfill" is the interview name for repairing
derived data *without breaking the live system doing it*. The repo ships the smallest honest rung:
`POST /ops/backfill-embeddings` (walk 128).

**The five design decisions (each with the shipped anchor):**

1. **Lazy repair vs batch backfill — pick by read pattern.** Lazy ("fix it when touched") costs
   nothing up front but never heals rows nobody reads, and puts repair latency on a user request.
   Batch heals everything but spends quota/CPU on rows that may never matter. The repo's call:
   retrieval QUALITY depends on the whole corpus being searchable (an unhealed row silently
   weakens every future answer), so batch — but operator-triggered, not automatic.
2. **The work queue is a QUERY, not a table.** `WHERE embedding IS NULL ORDER BY id LIMIT n` —
   the missing-ness itself marks the work, so there's no second "backfill_jobs" table to drift
   out of sync (walk-55's derive-don't-maintain). This works because the repair is IDEMPOTENT:
   re-embedding a row twice converges. A non-idempotent repair (e.g. "+= correction") would need
   a ledger of what's been repaired — say that fork out loud.
3. **Bounded bites + checkpoint-by-progress.** Clamp the batch (1..50 — caps are API), commit
   per row, oldest-first so repeated runs make monotone progress. A crash mid-bite loses
   nothing: the query finds the remainder next run. This IS the checkpoint — no cursor state to
   store because committed progress removes rows from the predicate.
4. **The backfill must not starve live traffic.** It shares the provider quota with real
   requests, so it runs in operator-sized bites at operator-chosen times (the lever model),
   never as a greedy loop. At real scale: a separate worker pool with its own rate limit and a
   "pause during business hours" dial; same principle, bigger plumbing.
5. **Stop on failure, report honestly.** The first embed failure means the dependency is still
   sick — finishing the bite burns quota for nothing. Return `missing_before / filled /
   remaining / stopped_on_error` — the response is the progress dashboard (Card 8: a lever's
   state must be observable).

**Scale-up story (name it, don't build it §3-7):** millions of rows → the query needs a partial
index on the predicate; bites become a worker with checkpointed ranges; dual-write-then-backfill
becomes the expand/contract pattern for REWRITING data (new column written by live code from
now on, backfill fills history, cutover when `remaining=0` — exactly how big migrations ship).
The repo's `_ensure_column` + this lever are that pattern at SQLite scale.

**Trap-Q:** *"why not just re-run the pipeline over everything after every change?"* — a full
reprocess is the nuclear backfill: correct, simple, and it torches quota/cost/time while the
live system fights it for capacity. The discipline is knowing which changes invalidate WHAT
(walk 125: a prompt edit invalidates cache reuse, NOT stored classifications; an embed-model
swap invalidates embeddings, NOT narrations) — and backfilling only the invalidated derivative.

## H27 — "How do you know your RAG assistant is failing users — and how does it get better?" (drafted — §3-14 walk 138)

The question behind the question: an assistant's quality is not a launch property, it's a LOOP.
The corpus rots (policies change), traffic drifts (new question shapes), and the model's
failures are silent by design — a fluent wrong answer looks exactly like a right one on every
infrastructure dashboard. "How do you know?" is really "show me the loop."

**The signal ladder (ranked by cost and bias — say it this way):**
1. **Structural signals, free and unbiased:** the retrieval sufficiency verdict (walk 134) —
   grounded/weak/empty per answer, computed from signals already in hand. The abstain/weak RATE
   is the earliest corpus-coverage alarm, and it needs zero users to cooperate. (Shipped:
   persisted per assistant turn, walk 138.)
2. **User signals, sparse and noisy but irreplaceable:** thumbs up/down captures the one thing
   nothing else can — whether the answer was USEFUL to the asker. Named, not built: the honest
   note is that ratings are biased (angry users click more) and sparse (<1% rate typical), so
   they calibrate the structural signals rather than replace them.
3. **Model-graded sampling, priced:** the faithfulness judge (walk 10) run over a SAMPLE of
   production answers — hallucination scoring with the calibrate-the-judge-first rule. Spend
   buys depth; it never replaces the always-on free layer (the H25 pyramid's shape, applied
   to answer quality).

**The mining step — gaps become backlog (shipped, `GET /ops/gaps`):** every weak/empty answer
is persisted WITH the question that exposed it. That list is not telemetry, it's a WORK QUEUE:
each row is a candidate policy doc. The loop closes mechanically — add the doc, re-ingest,
and the same question's verdict flips to grounded; the verdict_counts denominator turns the
feed into a rate worth alerting on (a gap COUNT without a denominator is a number without a
unit). Noise discipline: `unknown` verdicts (embed outages) are counted but never listed —
operational noise in a coverage backlog buries the real gaps (the day-one-guard instinct).

**The eval-set side of the loop (named, the 2026 practitioner finding):** a golden set frozen
at launch measures the launch distribution forever — "95% accuracy" on questions nobody asks
anymore. The upgrade: periodically cluster production queries and check the eval set REPRESENTS
them (a production cluster with <2% eval coverage = a blind spot); the gap feed is exactly
where those new eval cases come from. Walk-13's eval-rot answer, operationalized.

**Scale evolution:** at 10× the gap review is a human reading 20 rows a week; at 1000× it's
clustering gaps by embedding (dedupe "credit score" asked 400 ways into one backlog item —
the walk-9 canonical-key move in embedding space) + auto-drafting the candidate doc for human
review. The LOOP's shape never changes; only the mining gets machinery.

**Trap-Q:** *"why not just log every question and review them all?"* — review doesn't scale and
unsorted logs never get read; the design IS the triage (structural verdicts sort the haystack
before any human looks). And the inverse trap: *"abstain rate is dropping, are we better?"* —
not necessarily; check the sufficiency gate didn't get laxer and the denominator didn't shift
(a flood of easy questions lowers the rate without closing one gap). Rates need their
denominators interrogated — same discipline as the refusals-vs-failures split (H14).

## H28 — "Design a document-processing / intelligence pipeline" (drafted — walks 169–176, the P-V arc)

The enterprise FDE workload: invoices/statements/contracts in, trusted structured data out.
The trap is designing the EXTRACTOR; the design is the CUSTODY SYSTEM around it. Walk the
boxes in pipeline order, and at each one say what the naive design gets wrong.

**1. Ingest = identity + replay.** Identity is the content CHECKSUM, not the filename (same
bytes re-sent = same row; "invoice_final_v2 (3).pdf" is metadata). Keep the RAW bytes in
their own store — that's the replay lever: when the parser improves, you re-derive without
re-asking the customer. (Repo: `doc-intel/db.py` ingest + DocumentBlob; same shape as LLD
Card 16.)

**2. Parse is a LADDER, and the route is RECORDED.** Born-digital text-layer (free) → OCR
(named seam) → VLM (priced). The right rung is document-dependent, and parse dominates
latency+cost — so `parse_route` lands on the document row, because "which parser produced
this text?" is the first question of every extraction post-mortem. A scan with no text layer
fails NAMED (`NoTextLayer`), never as silent empty text — silent empty poisons everything
downstream and looks like a model problem.

**3. Extraction = proposal, verification = code.** Per field: `{value, evidence, confidence}`
where evidence is a VERBATIM quote the CODE verifies by containment. Fabricated quote →
dropped + confidence capped + flagged; missing quote → logged, never punished (asymmetric on
purpose — punish absence and the model learns to always invent). Confidence is clamped as
untrusted input. The schema is incentive design (LLD Card 24): a required field is an order
to fabricate.

**4. Routing: confidence is NOT a probability.** Per-field floors (tuned on YOUR corpus via
golden gates — floor changes without golden changes block CI) PLUS rule-validators that
RECOMPUTE checkable facts (totals arithmetic — confidence misses whole error classes). All
failures into ONE queue with NAMED reasons (`below_floor:total:0.6<0.8`), because a reviewer
triages reasons, not scores.

**5. The review loop is the product.** One page: value + quote-in-context + reasons + act.
Every correction does double duty — fixes the row AND mines a golden candidate (expected =
the human's value, latest-human-word-wins). The eval dataset is built from THEIR documents
during normal work. Track the auto-approve rate: rising = the loop works; flat = it died.

**6. Scale evolution (say the triggers, don't build day 1):** volume → parse workers behind
a queue (the P4 outbox/job shape — parse is the slow stage, status machine already has the
states); reviewers ≥2 concurrent → the review web app (named trigger in the honesty ledger);
multi-tenant → tenant_id at ingest + per-tenant floors (different corpora = different
calibration); OCR/VLM rungs → priced decisions with per-document route economics.

**Trap-Q:** *"Why not just send the PDF to a multimodal model and ask for JSON?"* — Works in
the demo, fails as a system: no parse route (post-mortems blind), no evidence to verify (trust
by vibes), no replay lever (model upgrade = re-upload everything), and the 5% error has no
address. The pipeline isn't overhead — it's where "which extractions do we doubt?" gets an
answer. (FDE S18 is this answer in sales clothes.)

**One-liner:** *"The extractor is 10% of the design; custody, provenance and the review loop
are the other 90% — and they're what the customer is actually buying."*

## H29 — "Your LLM platform runs on one box. Take it to N replicas — what breaks?" (drafted — walk 202)

The question behind the question: **do you know which of your guarantees secretly live in
process memory?** Single-box designs accumulate invisible assumptions; the senior answer is
an INVENTORY, not a shrug. Walk the narration platform's own guards and name each one's
distributed upgrade — every row below is shipped code with a known flip.

**Step 0 — the two honest buckets.** Split all state by WHERE it lives:
- **Already replica-safe (in the DB):** enrichment rows, idempotency keys (PK race already
  designed for — the walk-H3 "winner's row" rule IS the multi-replica answer), jobs table
  (claim-by-CAS = any number of workers), disputes/audit trails, chat sessions. The platform's
  CORRECTNESS story survives N replicas untouched — because every correctness decision was
  pushed into the DB from day 1. Say this first: it's the part most designs get wrong.
- **In-process, per-replica (the confession list):** circuit breaker state, load-shed counter,
  sliding-window rate limiter, MCP token buckets, semantic-cache hit counters. Each was a
  DELIBERATE §3-7 call at one replica — now each needs a named upgrade or a named acceptance.

**Step 1 — per-guard, the distributed verdict:**

| Guard (shipped) | At N replicas | Upgrade (and its cost) |
|---|---|---|
| Sliding-window limiter (mirrors Gemini's EXTERNAL quota) | N× the real quota reaches the provider — real 429s return | Shared Redis window (ticketing's Lua bucket is the shipped twin) — adds a Redis dependency + its outage posture (fail-open, shed backstops) |
| Circuit breaker | Each replica trips alone: replica-2 keeps burning timeouts on a down provider replica-1 already knows about | Acceptable at small N (each learns in ~threshold calls) — say it; at large N, shared breaker state in Redis, BUT a shared breaker is also a shared false-positive blast radius. Trade named, not hand-waved |
| Load shed (in-flight cap 8) | Per-replica cap is CORRECT — it protects THIS process's event loop. No change | The rare in-process guard that's right by construction — knowing which one NOT to move is the senior beat |
| MCP per-key buckets | A key gets N× burst by spraying replicas | Redis bucket (same Lua), or sticky-by-key routing at the gateway — sticky is cheaper but couples routing to auth |
| Semantic-cache counters (/ops/cache) | Each replica reports its own hit-rate; dashboards lie by N | Counters are OBSERVABILITY, not correctness: scrape per-replica and let Prometheus SUM — the walk-47 rule (fleet math is the scraper's job). The cache DATA is already in the DB — shared by construction |
| Worker sweep (stale jobs, purges) | N sweeps fire N× — duplicate re-sends, racing purges | scheduler_locks lease (ticketing walk-16, copied per the no-shared-libs rule): one leased tick fleet-wide; idempotent sweep actions remain the correctness net |
| Provider prompt cache (lesson 25) | GOOD news: provider-side, workspace-scoped — replicas SHARE hits. BAD: deploy = N replicas cold-start the same new prefix = write stampede | Single-flight warm (1 request, await first streamed token, then the rest) or a `max_tokens: 0` pre-warm in the deploy hook |

**Step 2 — the DB itself.** SQLite = one writer = the real single-box pin. The flip is
Postgres (H18's ladder), and the code was written for it: SQLAlchemy seam, CAS updates as
single UPDATE statements, no SQLite-only pragmas in logic. The subtle porting bug to NAME:
SQLite's single-writer serialization was silently masking write races that Postgres's MVCC
will let interleave — every CAS must be re-proven under concurrency, not assumed ported.

**Step 3 — what does NOT need solving (say it unprompted).** No sticky sessions (chat memory
is DB rows, any replica serves any turn); no distributed transactions (every cross-step flow
is already saga-shaped: checkpoint rows + idempotent retries); no leader election beyond the
lease (the sweeps are the only singleton work).

**Trap-Q:** *"Just put the breaker and limiter in Redis and you're done?"* — Now Redis is in
the request path of every call: its latency adds to YOUR p99 and its outage needs a posture
(fail-open = guards vanish under the exact load that needs them; fail-closed = Redis outage
becomes a full outage). The shipped answer: per-guard placement — quota mirror shared
(correctness vs an external meter), shed local (protects the local process), breaker local
until measured pain (false-positive blast radius). **"Where does this state live?" is
per-guard, never global.**

**One-liner:** *"Scaling out is an inventory problem: every guarantee either already lives in
the DB, gets a shared-store upgrade with a named outage posture, or is confessed as
per-replica — the failure mode is the guarantee nobody re-homed."*

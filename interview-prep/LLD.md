# LLD.md — Low-Level Design (OOP / design patterns) prep

**Pillar 3b of 4.** Grows each self-walk. See [`README.md`](README.md) for the dual mandate.

LLD = code-level design: patterns, class responsibilities, SOLID, testability. This repo is a
pattern museum already — this file maps **each pattern to the real file that uses it**, so the
interview answer is "yes, and here's where I used it and why," not a textbook recital.

---

## Pattern catalog (mapped to real code)

| Pattern | Where in repo | Why there (the LLD point) | Status |
|---|---|---|---|
| **Strategy** | `payment-service` payment methods | Each payment method = interchangeable algorithm behind one interface; add a method without touching the caller | mapped |
| **Adapter** | `payment-service` `UPIAdapter` etc. | Wrap a foreign gateway API into our uniform port; gateway-failure translated at the boundary | mapped |
| **Factory** | `payment-service` `PaymentGatewayFactory` | Pick the concrete adapter at runtime from method type; caller stays ignorant of construction | mapped |
| **Outbox** | `booking-service` `outbox/` | Defeat dual-write: atomic state + outbox row in one tx, async drain → at-least-once | mapped |
| **Registry + Command** | narration `tools.py` | Whitelisted tool registry; `execute_tool` = the only door; unknown/invalid → data-framed observation | mapped |
| **State machine** | `payment` (auth→capture), `dispute_agent` (named transitions) | Illegal transitions throw; terminal states sticky; the human gate is a state the agent can't construct | mapped |
| **Circuit Breaker** | narration `circuit_breaker.py` | Hystrix states, injectable clock, lazy transitions; trips only on transient whitelist | mapped |
| **Template Method / Protocol** | narration `JobQueue` (InMemory + Sqs) | One interface, two impls; moto re-proves the fake's behavioural claims | mapped |
| **Observer** | `TransactionSynchronization.afterCommit` (inventory confirm-key-delete, `AvailabilityCache.invalidateAfterCommit`) + Redis Stream consumer groups (walk 20) | Subscribers react to a subject's lifecycle without the subject knowing them: the tx is the subject, callbacks the observers; a NEW consumer GROUP = an observer joining with zero publisher change — Observer distributed | mapped (walk 23) |
| **Decorator** | Servlet filter ladder (correlation→shed→ratelimit wrapping MVC) + `HttpEventBus`'s RestClient `requestInterceptor` (adds the correlation header) + tenacity `@retry` wrapping the Gemini call | Behavior layered AROUND a core without touching it; ORDER is part of the design (the §9 refusal ladder) — chain-of-responsibility's sibling where every layer forwards | mapped (walk 23) |
| **Builder** | `RestClient.builder()…build()` (every client), `StreamReadOptions.empty().count(n)` fluent config | Many optional knobs → fluent staged construction instead of telescoping ctors; immutable product at `build()` | mapped (walk 23) |
| **Facade** | Micrometer behind `/actuator/prometheus` (all 4 ticketing services, walk 49) — SLF4J's metrics twin | One vendor-neutral API (`MeterRegistry`) in front of N backends (Prometheus/Datadog/StatsD): app code never names the vendor, the registry dependency picks it at runtime. The CONTRAST is the beat: narration's `/metrics` is hand-rolled (6 metrics, §3-7 — a facade for one backend is ceremony); ticketing gets JVM/HTTP/pool metrics FREE via the facade, paying with a dependency + someone else's metric names. Same decision as logging: nobody hand-rolls past ~a dozen metrics | mapped (walk 49) |

---

## LLD design prompts (rehearse — each anchors to code)
- **"Design a payment system supporting multiple methods."** → Strategy + Adapter + Factory, the exact `payment-service` shape. Draw the class diagram from memory.
- **"Design a rate limiter."** → sliding-window (`rate_limiter.py`); discuss token-bucket vs fixed-window vs sliding trade-offs.
- **"Design a retry mechanism."** → whitelist-only (429/503/504), budget → terminal; the parent-class "ignore-exceptions" trap (Bug 5) as the anti-pattern.
- **"Design a tool-calling registry safely."** → `tools.py`: typed args as the gate, single door, read-only whitelist.

## Deep cards (one per walk, from the backlog)

### Card 1 — ConcurrentHashMap internals (MobiKwik Q1) · [2026-10-25]

**The question:** "How does CHM achieve thread safety without locking the entire map?"

**The one-breath answer:** Java 8 CHM locks **per bin, lazily, and only for writes that
collide** — reads lock nothing at all. Three mechanisms, in escalation order:

1. **Reads are lock-free.** `get()` takes no lock ever: the bin table and each node's
   `val`/`next` are `volatile`, so a reader sees a consistent node chain via the Java
   memory model, not via mutual exclusion. This is why CHM read-throughput scales
   with cores while `Hashtable` flatlines.
2. **First write into an EMPTY bin = CAS, no lock.** `put()` on an empty bin does a
   compare-and-swap of the new node into the table slot. Uncontended inserts are
   lock-free; only a lost CAS race falls through to…
3. **Write into a NON-empty bin = `synchronized` on that bin's head node.** Not the
   Java-7 segment (16 coarse stripes), not the map — the single bucket being touched.
   Two writers collide only when they hash to the SAME bin.

**The supporting facts interviewers probe next:**
- **Treeify:** a bin past 8 nodes (table ≥ 64) becomes a red-black tree — worst-case
  bucket ops drop O(n)→O(log n), a hash-flood defence as much as a perf one.
- **`size()`:** no shared hot counter (that would be the contention CHM just removed) —
  a striped `baseCount` + `CounterCell[]` array summed on read; the count is an estimate
  under concurrency, and that's the contract.
- **Resize is cooperative:** threads that hit the map mid-transfer *help move bins*
  (`ForwardingNode` marks moved buckets) instead of blocking behind one resizer.
- **Iterators are weakly consistent** (never `ConcurrentModificationException`; may or
  may not see concurrent updates) — vs `Hashtable`'s fail-fast-under-lock.
- **No null keys/values** — `null` would be ambiguous with "absent" under concurrency
  (a `get()==null` can't tell "mapped to null" from "removed between my reads").
- **Compound ops need the atomic methods:** check-then-act (`if !contains → put`) is
  STILL racy on CHM; use `putIfAbsent`/`compute`/`merge` — the per-key CAS/lock makes
  those atomic.

**Trade-off table vs the alternatives:** `Hashtable` / `Collections.synchronizedMap` =
one lock for everything (correct, zero read scaling, fail-fast iterators);
Java-7 CHM = 16 segment locks (better, but a segment is still many bins);
Java-8 CHM = per-bin (reads free, writes collide only on the same bucket).

**Repo bridge (the answer's closer):** this is the in-memory cousin of the ticketing
concurrency ladder — CAS-then-lock escalation ≈ optimistic `@Version` (CAS at the DB row)
backed by pessimistic locks when contention is real; `putIfAbsent` ≈ Redis `SETNX`
(Week 1 seat lock); and narration's `reserve_llm_call` budget is a CAS loop in SQL.
Same design instinct at three altitudes: **lock the smallest thing, for the shortest time,
and prefer a compare-and-swap to a lock at all.**

---

### Card 2 — Design a rate limiter (the classic, now with TWO shipped anchors) · [2026-11-08]

**The LLD staple** ("design a rate limiter for an API") — and this repo ships **two different
algorithms for two different problems**, which is exactly the senior answer: the algorithm follows
the abuse shape, not fashion.

**1. The four algorithms, one line each:**
- **Fixed window** — counter per minute-bucket. Simple; **boundary burst bug** (2× limit straddling
  the boundary: 100 at :59 + 100 at :01).
- **Sliding window** — timestamps (or weighted two-window approximation) over a rolling period. Exact;
  memory ∝ requests (log variant). *(Shipped: `rate_limiter.py` on `/enrich`.)*
- **Token bucket** — capacity = allowed BURST, refill rate = SUSTAINED ceiling; lazy refill
  `tokens += elapsed × rate` (no background thread). *(Shipped: `token_bucket.py` on `/mcp`, Walk 8.)*
- **Leaky bucket** — queue drained at a constant rate: smooths OUTPUT (shaping), where token bucket
  caps INPUT (policing). Name it, rarely build it.

**2. The repo's "why two?" — the interview-separating beat:**
- `/enrich` guards a **hard EXTERNAL quota** (Gemini 5/min): a **sliding window** mirrors the
  provider's own accounting — "will the next call succeed upstream?" has an exact answer, and a
  burst allowance would just pre-spend the quota.
- `/mcp` guards **our own cheap capacity against a greedy client** (an agent looping a tool 10k×):
  a **token bucket** encodes "generous burst (one reasoning step fires 5–10 calls), bounded
  sustained rate" — a window with the same average would punish the honest burst.
- Both refuse with an **exact Retry-After** (arithmetic, not a guess: `(1 − tokens) / rate`), and
  per-key buckets mean a greedy client **starves only itself**.

**3. Concurrency (the follow-up they always ask):** FastAPI sync endpoints run in a threadpool →
real races → one `threading.Lock` around read-refill-spend (shortest critical section; same
instinct as CHM Card 1: lock the smallest thing). Injectable `clock=time.monotonic` (never
wall-clock — NTP steps backwards) is also what makes the tests deterministic.

**4. Distributed (the scale follow-up):** in-process buckets die at >1 replica (each pod = own
budget → N× the limit). Upgrade path: state into **Redis**, refill+spend as ONE atomic **Lua
script** (read-modify-write race otherwise), or approximate with `INCR + EXPIRE` windows; name the
trade — Redis hop latency + availability (fail-open vs fail-closed when Redis is down: for an
abuse-guard, fail-open; for a billing quota, fail-closed). *(Repo echo: Redis SETNX seat-lock,
ticketing W1.)*

**5. Where refusals sit (pipeline order matters):** `/enrich` pins replay → shed → quota(429) →
breaker(503) — cheapest-first, every refusal in microseconds (Hardening H4). `/mcp`'s bucket runs
after auth (budget is PER KEY — unauthenticated calls never touch it) and before the protocol
core (a refused call costs zero work — proven by a monkeypatched-core test).

---

### Card 3 — Distributed scheduled jobs: who runs the cron when there are N replicas? · [2026-11-08]

**The question** (every microservices interview, usually as a follow-up to "you have a background
job"): "you scale to 3 pods — now your @Scheduled sweep fires 3× per tick. Fix it."

**The menu, cheapest-first (know all four, justify ONE):**
1. **Do nothing — make the job idempotent.** Correct but wasteful: N replicas each re-do the work
   and each hammer downstream (the ticketing recovery sweep makes HTTP calls per row — 3 replicas =
   3× calls to inventory/payment at the worst moment). Idempotency is the FLOOR, not the fix.
2. **DB lease lock (hand-rolled ShedLock)** — *shipped, §3-14 walk 16*: one `scheduler_locks` row
   per job name; a replica wins the tick via ONE atomic upsert —
   `INSERT … ON CONFLICT (name) DO UPDATE SET locked_until = now() + lease WHERE locked_until <= now()`
   — affected-rows 1 = you own it, 0 = skip the tick. No SELECT-then-UPDATE race window exists:
   Postgres resolves concurrent PK upserts internally. (`SchedulerLockRepository.tryAcquire` +
   `SweepLease`, copied per service deliberately.)
3. **Row-level claims (`FOR UPDATE SKIP LOCKED`)** — *shipped for the outbox, walk 15*: replicas
   PARTITION the work instead of electing a leader. Right when per-row work is in-process and
   bounded; **wrong when the loop leaves the process** — holding row locks across HTTP calls
   invites lock timeouts + connection-pool starvation. This boundary (lease for the recovery sweep,
   SKIP LOCKED for the outbox) is the senior beat of the answer.
4. **Real coordination (ZooKeeper/etcd leader election, K8s CronJob, Quartz clustered).** Name
   them; at this scale they're a new failure domain for a janitor that runs once a minute.

**The details interviewers probe:**
- **Whose clock?** The DB's (`now()` in both branches) — replica wall clocks skew; one shared clock
  or the lease math lies.
- **Lease, not lock:** a crashed holder must FREE the job — `locked_until` expires on its own
  (55s lease < 60s tick), no unlock call to forget. Flip side: a sweep slower than its lease
  overlaps with the next winner → the lease *suppresses duplicates*, idempotency still owns
  correctness (answer #1 never goes away).
- **Failure posture:** lock table unreachable → **skip the tick** (fail-closed) — for a redundant
  janitor a missed minute self-heals, and if the DB is down the job's real work was doomed anyway.
  (Contrast: the rate limiter card's abuse-guard fails OPEN — posture follows what the guard protects.)
- **Why not Redis SETNX + TTL?** Works (it's the Week-1 seat lock!), but these jobs' state of
  record is Postgres — a second coordination store adds a second failure domain for zero gain here.

---

### Card 4 — "Design a cache for a read-heavy endpoint" (§3-14 walk 21; shipped twice in this repo)

**Anchors:** ticketing `AvailabilityCache.java` (cache-aside + single-flight, Redis) · narration
`semantic_cache.py` (semantic reuse, zero new infra) · `REDIS_LAB.html` C6 + drill §5.

**The pattern menu (know all four, defend one):**
- **Cache-aside (lazy)** — app reads cache → miss → reads DB → fills. App owns the logic; cache can
  vanish anytime. ← what we shipped, and the default answer for read-heavy + tolerant-of-staleness.
- **Read-through** — the cache itself loads on miss (library/sidecar owns it). Same shape, moved
  responsibility; needs a smarter cache component.
- **Write-through** — writes go cache+DB synchronously: fresh reads, slower writes, cache is now on
  the write path's availability budget.
- **Write-behind** — writes land in cache, flush async: fastest writes, and a cache crash LOSES
  committed-looking data — almost never right for money/seats.

**The five beats interviewers actually probe (each shipped, each one sentence):**
1. **Staleness budget first** — name it before naming a TTL ("grid may lie 3s; truth re-enforced at
   hold-time → a stale click = clean 409, never an oversell"). A cache without a stated staleness
   budget is a bug with good latency.
2. **Stampede** — TTL expiry under 10k pollers = 10k misses = the cache amplified the spike.
   Single-flight fill lock (`SETNX` + its OWN ttl = lease); losers wait bounded (3×50ms) then fall
   through to the DB — protect the DB, never convoy the user.
3. **Invalidation** — DELETE, never update-in-place (update races an older read and entombs stale
   data); delete AFTER commit (before-commit lets a reader re-fill from pre-commit rows). Honest
   residue: the classic load-old→delete→SET-stale race survives, TTL-bounded — say it, don't hide it.
4. **Failure posture** — degrade-to-source on any cache error (slower, never wronger); never let a
   Redis outage 500 a read. Same family as fail-open rate limiter: posture follows what's protected.
5. **What NOT to cache** — anything whose truth the cache would have to co-own (seat state at
   confirm time, payment status). Cache projections, never decisions.

**Cross-track twin:** the narration semantic cache is the same card with a different key function
(cosine ≥ 0.985 instead of showId) and a different invalidation hard-part (TTL + policy-version
bust shipped walk 25). One concept, two shipped variants = the interview flex.

---

### Card 5 — "Design a webhook receiver" (§3-14 walk 26; shipped in `payment-service/webhook/`)

**Anchors:** `WebhookSignatureVerifier.java` (Stripe scheme, openssl-parity-drilled) ·
`WebhookController.java` (POST /webhooks/gateway) · `PaymentService.applyGatewayEvent`.

**The threat model first (three attacks, three one-line defenses):**
- **Forgery** — HMAC-SHA256 over `"<ts>.<raw body>"` with a shared secret; the body can't be swapped
  under a valid signature because the signature covers the exact wire bytes.
- **Replay** — the timestamp lives INSIDE the signed payload (can't be bumped without the secret) +
  a tolerance window (300s); inside the window, replays die in the idempotent state machine.
- **Timing probe** — `MessageDigest.isEqual`, never `String.equals`, on the signature compare.

**The five receiver rules interviewers probe:**
1. **Verify the RAW body.** Bind-to-DTO-then-reserialize verifies YOUR formatting, not theirs —
   the classic broken implementation. `@RequestBody String`, parse only after the HMAC passes.
2. **401 before parsing** — unauthenticated bytes never reach the JSON parser or the domain. One
   uniform refusal body for missing/stale/forged (probing learns nothing — the auth-401 lesson).
3. **ACK fast, 2xx generously.** Gateways redeliver non-2xx forever: an authentic-but-malformed
   body or an unhandled event type gets logged + 200 (a 400 = infinite redelivery of a permanently
   broken message). Heavy work goes async after the ack (here it's a fast state write; at scale,
   enqueue).
4. **Idempotent core, conflicts logged not forced.** Redelivery is a feature; absorbing it is your
   job (state machine no-ops + a `webhook_events` ledger since walk 34 — the ledger exists because
   the state machine alone can't tell a REDELIVERY from a CONTRADICTION; seen event id = ack, zero
   state-machine involvement; recorded best-effort post-commit so the state machine stays the
   correctness story; `unknown_ref` never recorded — it's transient and must stay retryable). A
   webhook that contradicts local state (`captured` vs our REFUNDED) is a RECONCILIATION item logged
   as `webhook_state_conflict`, never force-applied — the two ledgers diverged and a human owns that.
5. **Unknown `gatewayRef` is not an error** — the webhook can RACE your own commit (real gateways
   fire fast); ack + log, the redelivery finds the committed row.

**The question behind the question:** "why webhooks at all?" — polling the gateway for capture
status burns rate limits and adds latency; the webhook is the gateway's outbox. Pair beats:
delivery is at-least-once (hence idempotency), ordering is NOT guaranteed (hence state-machine
guards, not sequence assumptions), and your availability becomes part of THEIR retry budget.

---

### Card 6 — SOLID, one SHIPPED example per letter (+ composition-over-inheritance)

The interview failure mode is reciting definitions. The senior answer is one shipped example per
letter plus the story of what BREAKS when the letter is violated — every example below is real code
in this repo, most with the violation caught live.

| Letter | The shipped example | What breaks without it |
|---|---|---|
| **S** — single responsibility | `WebhookSignatureVerifier` (pure crypto, no Spring) ≠ `WebhookController` (HTTP: raw body, 401-before-parse) ≠ `PaymentService.applyGatewayEvent` (state machine). Three reasons to change, three units. | Crypto buried in a controller can't be standalone-verified — walk 26's byte-for-byte openssl parity run was possible BECAUSE the verifier is a plain class. |
| **O** — open/closed | The payment `PaymentGateway` adapter family: adding a new rail = ONE new adapter class + a factory row — zero edits to shipped adapters. Same seam twice more: `EventBus` gained the Redis-Streams transport (walk 20) and `LedgerRecordingGateway` added ledger recording (walk 27) **without touching any existing adapter or caller**. | Every new rail edits a god-switch; every edit re-risks tested code. OCP is why walk 27 shipped in an afternoon. |
| **L** — Liskov substitution | `EventBus`'s contract is BEHAVIORAL, documented on the interface: "publish MUST throw on failure." `HttpEventBus` and `RedisStreamEventBus` both honor it, so `OutboxPublisher` re-tries un-stamped rows identically under either. Python twin: `SqsJobQueue` vs `InMemoryJobQueue` — the moto tests RE-PROVE the fake's behavioural claims (visibility timeout, fresh receipts). | A transport that swallows failures "to be nice" silently downgrades at-least-once to at-most-zero — type-compatible, contract-broken. LSP is about the promises, not the signatures. |
| **I** — interface segregation | `GatewayLedger` split from `PaymentGateway` (walk 27): *auditing is not moving money*. `ReconciliationService` depends on `snapshot()` only — it structurally CANNOT charge anyone. | One fat interface = the reconciliation job holds charge-capable powers it never needed; blast radius for free. |
| **D** — dependency inversion | `JobQueue` protocol: the worker depends on 4 methods, not on SQS — the in-memory queue, moto, and real SQS all plug in. Same seam: `EventBus`, `model_router.client_for`, the mocked `PlatformTransactionManager`, every injectable clock. | Without the seam there is no test suite: DIP is not an aesthetic — it is WHY 463 Python tests + 125 Java tests run with zero Docker/network. |

**Composition over inheritance — the one story to tell:** `LedgerRecordingGateway` (walk 27).
The need: record every successful money movement across THREE adapters (UPI/wallet/netbanking).
Inheritance answer = three subclasses (`LedgerRecordingUPIAdapter`…), each re-shadowing the parent,
duplicated per new rail forever. Composition answer = ONE decorator that wraps ANY `PaymentGateway`
at factory-index time — zero adapter edits, works for the fourth rail before it exists. The filter
ladder (correlation → shed → rate-limit) is the same idea at the HTTP layer: behaviors stacked by
composition, order explicit, each testable alone. **Rule of thumb to say out loud:** inherit only
for a true is-a with stable contracts; compose for bolting on behavior — and note Java's modern
nudge (records + sealed interfaces) points the same way.

**Probe you should expect:** "SOLID kills YAGNI — isn't an interface for one impl overengineering?"
Honest answer: yes, sometimes (§3-7 here). The seam earns its place when a SECOND impl is *planned*
(EventBus → SNS is the ticketing roadmap) or when the seam IS the test strategy (JobQueue). An
interface with one impl, no test seam, and no roadmap is ceremony — delete it.

---

### Card 7 — "Design an idempotent consumer" (§3-14 walk 39; shipped FOUR times in this repo)

**The setup line that frames everything:** every real delivery system is **at-least-once**
(outbox retries, SQS redelivery, webhook gateways, stream PEL re-reads) — "exactly-once
delivery" is not a thing you can buy; **exactly-once EFFECT is a thing you build at the
consumer**. The interview question is: build it.

**The menu (all four shipped here — walk the ladder, cheapest first):**
1. **Natural idempotency** — make the operation a no-op on repeat (state machine refuses an
   already-made transition: `Payment` named transitions; a replayed `payment.captured` on a
   CAPTURED row is clean). Cheapest, but it can't tell *replay* from *contradiction* — both
   read as "refused".
2. **Dedup by event id, table-backed** — `notification-service`: fast `findByEventId` skip +
   the **unique-constraint catch for the race** (two replicas pass the SELECT simultaneously;
   exactly one INSERT wins, the loser catches and drops). The SELECT is the fast path, the
   constraint is the correctness path — say both or you've only designed the happy path.
3. **Status-column CAS as the dedup** — narration `worker.py`: `claim_ingest_job` flips
   `QUEUED|FAILED → PROCESSING` in ONE UPDATE; a redelivered message matches zero rows and
   is acked away. No second table — the job row's status column IS the processed-ledger.
4. **Dedicated event ledger** — payment `webhook_events` (walk 34): event_id PK, checked
   BEFORE the state machine, so a REDELIVERY acks as `duplicate_event` and never pollutes
   the `webhook_state_conflict` signal. This is rung 1's missing disambiguation, bought
   with one table. The subtle beat: **`unknown_ref` is deliberately never recorded** —
   recording a transient outcome makes the legit retry read as a duplicate forever.

**The probes an interviewer runs (and the shipped answers):**
- *"Two replicas, same message, same instant?"* — rung 2's constraint catch / rung 3's
  single-UPDATE CAS: the DB serializes, exactly one winner, by construction not by luck.
- *"Where does the dedup key come from?"* — the PRODUCER mints it once (outbox row id /
  gateway event id / client Idempotency-Key), it rides the message; a consumer-side hash of
  the payload is a trap (two legitimate identical payments hash identical).
- *"Ack before or after the work?"* — after the idempotent effect COMMITS (stream consumer
  XACKs post-commit; ack-first = at-most-once, silently lossy).
- *"Does the ledger grow forever?"* — yes, name it honestly: TTL/partition eviction is the
  prod upgrade (same answer as H3's idempotency-keys TTL — a product call, not a default).

**One-sentence close:** *"at-least-once delivery + an idempotent consumer = the
exactly-once illusion — and the consumer earns it with a key the producer minted."*

---

### Card 8 — "Design the OFF switch" (ops levers; §3-14 walk 44 — five shipped anchors)

**The question behind the question:** *"your new feature misbehaves at 3am — what does on-call
do?"* If the answer involves a deploy, the design is incomplete. Every risky path in this repo
ships with a **no-deploy lever**, and the lever taxonomy is the card:

| Lever type | What it does | Shipped anchor |
|---|---|---|
| **Kill switch** | binary OFF, feature vanishes | `SEMANTIC_CACHE_ENABLED` (walk 29 — born FROM an incident: the cache served wrong answers under mock embeddings; the fix shipped WITH its own disable) |
| **Feature gate** | new path OFF by default, flip on deliberately | `booking.waitingroom.enabled` (born WITH the feature — a sale-day mechanism must not gate ordinary Tuesdays), `notification.stream.enabled` |
| **Transport/impl switch** | same contract, different backend | `booking.outbox.transport` http\|stream (`matchIfMissing=http` — absence means the OLD behavior, never the new one) |
| **Dial** | bounded tuning, not on/off | shed `inflight-cap`, bucket capacity/refill, `SEMANTIC_CACHE_TTL_HOURS` (≤0 doubles as a kill) |

**The four design rules (say these, not the table):**
1. **New risky path defaults to the OLD behavior.** Absent config = pre-feature semantics
   (`eventId` absent → walk-26 dedup; transport absent → http). Rollout is opt-in; rollback is
   deleting a line.
2. **The lever is config/env, never code** — flipping it must not need a build, and at this
   repo's scale a restart is acceptable and SAID (a true no-restart flag service is the next
   rung — name it, don't fake it).
3. **The lever's STATE is observable.** `/ops/cache` exposes `enabled` + `ttl_hours` — a switch
   nobody can read is a 3am mystery ("is it off, or broken?"). RUNBOOK row 6 points at it.
4. **Fail posture is part of the lever.** The waiting room and rate limiter fail OPEN (guard
   protects capacity; its outage must not lock the door); an eval gate fails CLOSED (exit 1).
   One sentence each — posture follows what the thing protects.

**Trap Q:** *"why not a feature-flag service (LaunchDarkly)?"* — §3-7: at one deployable with
env-config restarts, a flag service is ceremony; the flip condition is many services × many
flags × no-restart requirements × percentage rollouts. Name the upgrade, defend the current rung.

---

### Card 9 — "Design an audit log" (§3-14 walk 56 — four shipped anchors, four different lessons)

**The trap:** treating "audit log" as one thing. This repo ships FOUR, and each answers a
different question — naming which one the interviewer means is the first senior move:

| Anchor | Audits what | The lesson it carries |
|---|---|---|
| `tool_invocations` (P5) | every tool attempt, ok AND failed | **The executor writes the audit, never the model** — the model's narrative of what it did is not evidence; rows are written by the ONE door (`execute_tool`), so a fabricated "I ran the tool" ships with an empty trail |
| `agent_steps` (P6) | the agent's INTENTION, then its outcome | **Checkpoint-then-execute** — the intention row lands BEFORE the tool runs, so after a crash you can tell "decided but didn't act" from "acted but didn't record" (write-after can't) |
| `webhook_events` (walk 34) | which deliveries were seen | **An audit row can carry load-bearing semantics** — here the PK IS the dedup; and the `unknown_ref` rule (never record a transient outcome) shows an audit log can LIE by being too complete |
| `llm_calls` (P7) | every wire attempt + tokens/outcome | **Non-fatal writes on an observability log** — telemetry failure must never fail the request (own session, swallowed errors); contrast: `agent_steps` writes are FATAL-path because they're correctness, not observability |

**The design questions to walk, in order:**
1. **Correctness log or observability log?** Decides the write posture: in-transaction and
   fatal (`agent_steps`, `webhook_events`) vs best-effort post-commit and swallowed
   (`llm_calls`, walk-34's ledger record). One table can't be both — pick per table.
2. **Who writes?** The boundary/executor, never the actor being audited (the P5 rule).
   Self-reported audit = no audit.
3. **Append-only discipline:** no UPDATE/DELETE on audit rows (the P6 trail is the agent's
   MEMORY — editing it rewrites history); retention = a separate, deliberate sweep
   (walk-52's TTL pattern — opt-in, semantics named), never in-place mutation.
4. **What's deliberately NOT recorded:** walk-34's `unknown_ref` — recording a transient
   state makes the log assert something false later. An audit log's honesty includes its
   omissions.
5. **Reading it back:** every log above is queryable by the id that correlates it
   (session_id / dispute_id / event_id / correlation id) — an audit log you can't JOIN to
   the incident is a write-only diary.

**Trap Q:** *"why not one generic `audit_events` table?"* — because the four postures above
conflict (fatal vs non-fatal, PK-semantics vs append-many, per-key vs global); a generic
table forces ONE posture on all of them. Split by posture, not by entity (§3-7's cousin:
the right number of audit tables is the number of distinct write-postures you need).

---

### Card 10 — "Design a state machine" (§3-14 walk 61 — three shipped machines, one discipline)

Every junior draws the circles-and-arrows; the interview is in the ENFORCEMENT. Three shipped
machines, each adding one rule:

| Machine | States | The rule it teaches |
|---|---|---|
| `Payment` (W3 + walk 12) | CREATED→AUTHORIZED→CAPTURED / FAILED / REFUND_PENDING→REFUNDED | **Named transitions only + guard ORDER is law**: `markFailed()` checks money-moved BEFORE terminal — reversed, REFUND_PENDING could silently flip to FAILED and erase a refund obligation (the walk-12 caught bug) |
| `disputes` (P6) | OPEN→EVIDENCE_GATHERED→PROPOSED→APPROVED/REJECTED/ESCALATED | **A state can be a STRUCTURAL permission**: APPROVED is reachable only through the human route — the agent's schema cannot construct the transition (3-layer proof incl. the AST tripwire) |
| `ingest_jobs` (P4) | QUEUED→PROCESSING→DONE/FAILED/DEAD (+ walk-35 un-park) | **The status column can BE the lock**: claim = one CAS UPDATE whose WHERE lists legal source states — dedup, concurrency control, and the transition rule in a single statement |

**The enforcement ladder (say it bottom-up):**
1. **Methods, not setters** — `markCaptured()`, never `setStatus(...)`: the transition rule
   lives WITH the transition; a setter is a state machine on the honor system.
2. **Illegal transitions THROW** (with an actionable message — "already CAPTURED; use the
   refund path"): silence is how money bugs hide.
3. **Terminal states are sticky** — define `isTerminal()` once; every mutator consults it.
4. **DB-level CHECK constraint on the status column** — a typo'd state string fails at write
   time, not as a row the sweep silently never matches (jobs + disputes both ship this).
5. **Concurrent transitions = CAS**, not read-modify-write: `UPDATE ... WHERE status IN
   (legal_sources)` — zero rows touched means someone else won; that's an answer, not an error.

**The probes:** *"who may trigger each transition?"* (dispute's human gate — actor is part of
the transition's signature); *"what does a crash between decide and act leave?"* (P6's
checkpoint-then-execute: the intention row tells you); *"history?"* (every machine here pairs
with an append-only log — Card 9; the state row is the PRESENT, the log is the PAST).
**Trap Q:** "why not a generic state-machine library?" — the rules above are 30 lines per
entity and each machine's hard part is DOMAIN (guard order, the human gate), which a library
can't know; the library earns its place at ~dozens of machines or runtime-configurable flows (§3-7).

---

### Card 11 — "Wrap a flaky third-party API" (§3-14 walk 67 — shipped twice: `service.py` and `PaymentClient`)

**The prompt:** *"Design a client wrapper for a third-party API that times out, rate-limits you,
and occasionally returns garbage. Your service must survive it."* This repo shipped the answer
twice — Python around Gemini (`service.py` + friends) and Java around the payment gateway
(`PaymentClient` + Resilience4j) — and the LAYERS are the design:

1. **Timeout first, always bounded.** Nothing else matters if a call can hang forever: a hung
   call holds a thread/slot and turns the dependency's latency into YOUR outage. (Gemini client
   timeout; `RestClient` request-factory timeouts.)
2. **Retry on a WHITELIST, never a blanket.** Only transient classes retry (429/503/504 +
   timeouts via tenacity; Resilience4j whitelist). The twice-learned trap (Bug 5 + the
   `InstructorRetryException` wrap): a blanket retry resubmits caller errors and non-idempotent
   work; a parent-class match quietly widens the whitelist. Retry count × fan-out is your
   amplification factor — budget it (`max_retries=1` for the rewrite nicety vs full budget for
   the main call: the retry budget follows the VALUE of the call).
3. **Breaker above the retries.** Retries handle a blip; the breaker handles an OUTAGE
   (fail-fast 503 + Retry-After in microseconds, HALF_OPEN probe). Key decision: what counts as
   "down" — `counts_as_provider_down` whitelists the same transient classes; a 400 means the
   provider is ALIVE (records breaker-success). One breaker per shared-fate upstream, not per
   route.
4. **Classify errors AT the wrapper boundary.** The wrapper's job is translating "their" errors
   into YOUR vocabulary (transient / caller-error / provider-down / garbage). Garbage-in-200 is
   still an error: validate the response shape at the boundary (Instructor/Pydantic; the
   gateway adapter's response checks) so callers never branch on raw provider exceptions.
5. **Observability rides along.** Every wire attempt is a telemetry row (`llm_calls`,
   non-fatally written); the wrapper is the ONE place that sees every call, so cost/latency/
   outcome accounting lives here, not sprinkled through callers.
6. **Idempotency where the caller retries.** If the wrapped call MOVES anything (money, spend),
   the wrapper's caller needs replay protection (Idempotency-Key on /enrich; gateway_ref +
   state machine on payments) — a perfect retry policy still double-spends without it.

**The order is the design:** timeout ⊂ retry ⊂ breaker ⊂ caller-idempotency — each layer
assumes the one below is bounded. **Probes:** *"why not retry on every exception?"* (rung 2's
trap); *"breaker per endpoint or per provider?"* (shared fate); *"the provider returns 200 with
an empty body?"* (rung 4 — garbage-in-200); *"where do you put the metrics?"* (rung 5 — the
choke point). **Trap Q:** "just use the SDK's built-in retries?" — fine for rung 2's mechanics,
but the SDK can't know your whitelist semantics, your breaker's shared fate, or your telemetry
vocabulary; wrap the SDK, don't scatter it (every caller importing the raw SDK = N copies of
this card done inconsistently).

---

### Card 12 — "How do you make this testable?" (§3-14 walk 72 — the five seams, all shipped)

**The prompt:** *"this code calls an LLM, reads clocks, talks to a DB, runs forever, and shares
state — how do you test it without network, Docker, or flakes?"* The answer is SEAMS — a seam
per nondeterminism source — and this repo ships all five:

1. **Clock seam.** Anything time-driven takes an injectable `now`/monotonic source:
   `circuit_breaker` (state transitions), `job_queue` (visibility timeout), `token_bucket`
   (refill arithmetic), `insights(now=)` (overdue ratios), `WebhookSignatureVerifier` (replay
   window). Tests advance time by passing a number — no `sleep`, no flake. The rule: *if the
   code reads the wall clock, the test is racing it.*
2. **Boundary seam (the expensive/external call).** The LLM/embedding is a parameter
   (`embed_fn`, the Instructor client's mock point, the judge's injectable `llm`) — the suite
   mocks the BOUNDARY, not internals. Dividends beyond speed: the fresh-clone bug class dies
   (no key needed to collect tests) and **CI holds zero secrets** (a workflow that can't leak a
   key never holds one).
3. **Lifecycle seam.** An infinite loop is untestable; a loop with injectable
   `shutdown: Event` + `session_factory` (walk 70's `run_forever`) is three deterministic
   tests — including the structural "a raising session_factory proves zero iterations after
   shutdown". Java twin: the **mocked `PlatformTransactionManager`** runs the
   `TransactionTemplate` lambda so DB-less tests exercise the full transactional flow — mock
   the MANAGER, keep the orchestration real.
4. **Shared-state hygiene.** Module-level state (breaker, cache stats, buckets) makes test
   ORDER a hidden input — every one gets an autouse reset fixture. The walk-52 catch is the
   same lesson inverted: a module fixture's cleanup list is a silent contract; new tables mean
   new cleanup owners.
5. **Mock physics must match prod physics.** The walk-29 war story: constant mock embeddings
   made ANY two texts cosine-1.0 "near-identical", so the semantic cache false-hit six
   unrelated tests. The mock was syntactically fine and physically wrong. Fix was a genuine
   prod lever (the kill-switch) + suite-default OFF — but the LESSON is the card: **a mock
   that violates the real component's invariants tests a system that doesn't exist.**

**Probes:** *"why not Testcontainers everywhere?"* — the invariants worth pinning (state
machines, orchestration, idempotency) live in application logic; DB semantics get targeted
live evidence (Week-3 drills) — match the tool to the invariant, not the fashion. *"what do
you deliberately NOT mock?"* — your own pure logic (rank math, chunker, redaction) and the
DB-in-SQLite where its semantics ARE the test subject. **Trap Q:** "100% coverage?" — the
suite's job is pinning INVARIANTS cheaply enough to run on every commit (485 tests, zero
network, zero Docker, zero secrets); coverage of glue that can't break alone is cost without
information.

---

### Card 13 — "Design a list endpoint" (§3-14 walk 76 — the boring endpoint everyone designs wrong)

**The prompt:** *"GET /orders — just list them."* The trap is that it sounds beneath design.
The five rules, each with a shipped anchor and a real failure it prevents:

1. **Ordering must be TOTAL, not vibes.** `ORDER BY created_at DESC` alone is engine-arbitrary
   on ties — the walk-29 live catch: a same-microsecond tie flaked 1-in-3 test runs, and in
   prod the same rows would SHUFFLE between pages (an item seen twice, another never) because
   pagination over a partial order is nondeterministic. Fix = a unique tiebreaker (`id`) in the
   ORDER BY. *Rule: the sort key set must be unique, or pagination is a lottery.*
2. **Caps are API, not suggestions.** `per_section` clamps to 1..20 (digest, walk 54); hostile
   `?limit=1000000` CLAMPS, never errors and never dumps — an unbounded list endpoint is a DoS
   lever and a memory bomb (and "error on big limit" just teaches clients to binary-search your
   cap). Declare the cap in the response so clients can see it.
3. **Scope before query.** The list is ALWAYS "yours": key-scoped WHERE at the repository
   layer (`list_disputes_for_key`), existence-hiding on the item route it pairs with. A list
   endpoint that forgets scoping is an IDOR dump with pagination.
4. **Offset pagination is fine until it isn't — name the flip.** Offset+limit (shipped —
   right-sized for these volumes, §3-7) degrades two ways at scale: `OFFSET 100000` scans and
   discards, and concurrent inserts shift pages mid-walk. The upgrade is keyset/cursor
   (`WHERE (created_at, id) < (last_seen...) ORDER BY ... LIMIT n`) — stable under writes,
   index-walking, no skip cost. Rule 1's unique sort key is exactly what makes keyset POSSIBLE —
   do rule 1 now and the migration is mechanical.
5. **The list row is a PROJECTION, not the entity.** Summaries list; details live on `/{id}`
   (DisputeResponse vs DisputeDetail) — otherwise every list is N fat payloads and every new
   detail field fattens it further. Decide field-by-field what a ROW needs.

**Probes:** *"user on page 3 while rows are inserted?"* (offset shifts, keyset doesn't — say
which you shipped and why it's enough); *"deleted item mid-pagination?"* (keyset skips it
cleanly; offset may shift-skip a neighbor); *"filter + sort on anything?"* (every exposed sort
column is an index commitment — expose what you indexed, not what the ORM can emit). **Trap
Q:** "why not return everything and let the client filter?" — you've just made your DB's
working set a function of the client's patience (cap rule), shipped your whole table to anyone
scoped in (rule 3 only limits WHOSE rows), and frozen your entity shape into a public contract
(rule 5).

---

### Card 14 — "Design a notification system" (§3-14 walk 81 — notification-service is the shipped skeleton)

**The prompt:** *"users must get notified when their booking confirms."* The shipped skeleton
(notification-service + outbox + stream) already answers the hard half; the card is knowing
WHICH decisions were the hard half:

1. **Delivery to the notifier is the hard part, not the email.** The producer side is the
   outbox pattern (state change + event row in ONE tx — dual-write defeated), transport is a
   SEAM (`EventBus`: HTTP webhook / Redis Stream / SNS later — the interface is the migration
   plan), and the consumer is IDEMPOTENT by event_id (fast SELECT + unique-constraint race
   catch) because every transport worth having is at-least-once. Get this spine wrong and no
   template engine saves you.
2. **Poison and overload are design inputs.** Malformed event → DLQ + ack (never wedge the
   tick); repeated failure → park-after-N (XPENDING counter); a dead consumer's work → leased
   takeover. The notification system is where "someone else's bug" arrives as YOUR queue
   backlog — the triage commands (XLEN/XPENDING/DLQ) are part of the design, not ops trivia.
3. **The send itself is a flaky third-party call** — Card 11 applies verbatim (timeout,
   whitelist retry, breaker per provider, telemetry). Plus the notification-specific rule:
   retries must be idempotent AT THE USER ("payment confirmed" twice is embarrassing;
   "OTP" twice is a security ticket) — the dedup key extends to (event_id, channel).
4. **Separate the WHAT from the HOW.** The event carries facts (bookingId, status,
   correlationId); rendering (template, locale, channel formatting) happens at the edge.
   Events with pre-rendered prose can't add a channel without re-publishing history.
5. **Name the unbuilt tiers honestly (§3-7):** user preferences/opt-outs, quiet hours,
   digest batching ("5 updates" instead of 5 pings), per-channel providers with failover,
   read receipts. Each is real work with a trigger (first user complaint about volume =
   preferences; first provider outage = failover) — none is needed to make the SPINE correct,
   which is why the spine shipped first.

**Probes:** *"exactly-once delivery?"* — doesn't exist on the wire; exactly-once EFFECT via
idempotent consumer (Card 7's ladder). *"notification ordering?"* — per-entity ordering via the
stream key / single consumer group; global ordering is a non-requirement to push back on.
*"user gets 3 notifications for one booking?"* — three different bugs (producer re-publish /
redelivery / render-level duplicate), three different dedup layers; say which layer catches
which. **Trap Q:** "just call the email API from the booking service?" — that's the dual write
(booking commits, email call fails = silent no-notify; email sends, tx rolls back = ghost
notify) — the outbox exists precisely because this shortcut fails both ways.

---

### Card 15 — "Design an ID generator" (§3-14 walk 87 — five ID types already shipped, each for a reason)

**The prompt:** *"we need unique IDs — design the generator."* The counter-question that shows
seniority: **unique for WHOM, minted by WHOM, and does ordering matter?** This repo ships five
different answers because those answers differ:

1. **Random, server-minted (UUIDv4)** — chat sessions, disputes, ingest jobs. No coordination,
   no information leak (a sequential id leaks volume and invites enumeration — the
   existence-hiding 404s would be half-defeated by guessable ids). Cost: 128 bits, no ordering,
   index-page scatter at serious write rates (name time-ordered UUIDv7 as the fix).
2. **Content-derived (checksum)** — policy ingest identity. The ID IS the dedup: same bytes,
   same id, idempotent re-ingest with zero stored state. Use when "same thing again" must be
   detectable without asking anyone.
3. **Client-minted (Idempotency-Key, event_id)** — the ONLY party who knows "this is the same
   attempt" is the one retrying; the server minting it would be a contradiction. Design burden
   shifts to validation (key reuse with a different body = 422) and retention (walk-52 TTL).
4. **Foreign/reference (gateway_ref)** — someone else's ID stored for correlation; never
   assume its format, never mint lookalikes (`unknown_ref` handling exists BECAUSE their id
   arrives before our commit sometimes).
5. **DB sequence (auto-increment PKs)** — internal rows where locality and JOIN cheapness win
   and the id never leaves the system. The rule: sequences INSIDE, opaque ids AT the boundary
   (and the walk-29 pagination tiebreaker shows even internal sequences earn contract duties).

**The distributed question ("snowflake?"):** sequence needs coordination across nodes →
snowflake-style = timestamp + node-id + per-node counter (sortable, coordination-free, but
clock-skew and node-id assignment become YOUR problems — the consistent-hash ring's lesson:
infrastructure you mint, you operate). This repo deliberately never needed it: UUIDs for
boundary ids + single-writer DB for internal ones (§3-7 — name the rung, don't build it).

**Probes:** *"why not auto-increment for session ids?"* (enumeration + volume leak + multi-node
later); *"two clients send the same UUID?"* (collision ≈ never by math, but HOSTILE duplicates
are an idempotency question, not a probability question — the PK race's winner-stays rule);
*"sortable ids?"* (UUIDv7/snowflake — say what you'd pay: time leaks into the id). **Trap Q:**
"one global ID service for everything?" — now every mint is a network hop with a SPOF, and the
five jobs above WANTED different properties; the generator was never the design — the
unique-for-whom table was.

---

### Card 16 — "Design a document ingestion/upload service" (§3-14 walk 92 — `/policies/ingest` + the P4 async door are the shipped skeleton)

*Asked as "design a file upload service" / "users upload PDFs for your RAG — design the intake."
The amateur answer designs the upload box; the shipped answer designs what makes a re-sent,
oversized, half-processed, hostile document SAFE. Five decisions, every one live in this repo:*

1. **Identity = content checksum, not filename.** `policies/ingest` is idempotent BY CHECKSUM —
   the same bytes re-sent (retry, nervous double-click, afternoon of S9 iteration) dedup to the
   first row; filename is metadata, two customers' "policy.pdf" never collide. This one decision
   buys the retry story for free (Card 7's cousin: content identity IS the dedup key).
2. **Raw bytes and derived data live in different stores.** Raw doc → S3 (cheap, dumb, durable);
   chunks/embeddings/rows → the DB the queries hit. The raw copy is the REPLAY lever: re-chunk,
   re-embed with a better model, re-run after a bug — all without asking the customer to
   re-upload (P2 D4's exact split).
3. **The door is cheap; the work is async.** Validation that must refuse (size caps as API,
   type allowlist, auth) happens AT the door in microseconds; parsing/chunking/embedding goes
   behind a **202 + job row** (P4): the status column is the state machine, attempts are
   budgeted, DEAD is parked-not-lost, and the retry lever (`/jobs/{id}/retry`) un-parks without
   DB surgery. Never let a 50MB parse ride the request thread.
4. **Treat the document as hostile input.** It feeds an LLM pipeline, so injection-shaped text
   WILL arrive: data-framing in prompts, earned citations overwritten in code, PII redaction
   BEFORE anything derived persists (the pii.py placement rule — redact once, upstream of
   embed/cache/logs). Parsing failures are a per-item FAILED state, not a batch poison (walk-1's
   batch-isolation rule).
5. **Chunking is a versioned, pure function.** The chunker takes bytes → chunks with no I/O
   (testable without a file), and its PARAMETERS are data you store alongside the chunks —
   because the first production question after a retrieval miss is "which chunking produced
   this?" (eval_runs' rubric-versioning rule applied to ingestion).

**Probes to expect:** resumable/multipart upload (name S3 presigned-multipart — the door hands
out URLs, bytes never transit your API); virus scanning (a pipeline STAGE before parse, same
job-row state machine); quota per tenant (the 429 valve already sits at the door); "what if
embedding is down mid-ingest?" — rows persist with embedding=None and BM25 resurrects them
(P7's lexical-wider-than-dense rule), backfill is a sweep.

**Trap-Q:** *"just stream the file into the LLM?"* — then every retry re-pays the parse AND the
tokens, nothing is replayable, and the 10×-dirty day (S2) has no custody ladder. The upload
service's real product is the AUDIT TRAIL from raw bytes to answer.

---

### Card 17 — "Two requests race for the same row — walk me through your options" (§3-14 walk 97 — SIX shipped concurrency controls)

*Asked as "how do you stop double-booking a seat?" or "optimistic vs pessimistic locking?". The
senior answer isn't picking one — it's the decision table, and this repo shipped SIX different
controls because the WORKLOADS differ. Walk the table, each row live code:*

| Control | Shipped at | When it's right | What it costs |
|---|---|---|---|
| **Optimistic `@Version`** | Seat entity (W1) | conflicts RARE, retry cheap, short tx | losers pay a retry; starvation under hot contention |
| **Distributed lease (SETNX + TTL)** | Redis seat hold (W1); cache fill-lock (w21) | cross-process mutual exclusion, crash-safe via TTL | a lie after TTL expiry — holder must re-check; clock faith in Redis |
| **Pessimistic row claim (SKIP LOCKED)** | outbox drain (w15) | work-queue "each row to exactly one worker", in-process, bounded | locks held across the work — only safe when the work is small/local |
| **Status-column CAS** | `claim_ingest_job`, `requeue` (P4/w35); `reserve_llm_call` (P6) | the state machine IS the lock; audit-friendly, no lock infra | one UPDATE per attempt; needs a terminal-state design |
| **Leased tick (scheduler_locks)** | all 3 janitor sweeps (w16/18) | "one replica per tick" where work does NETWORK I/O | duplicate work still possible at lease boundary — idempotency stays the correctness story |
| **In-process `threading.Lock`/Semaphore** | token_bucket (w8), load-shed counters (H4) | single-process counters, microsecond sections | protects NOTHING across replicas — say it before the interviewer does |

**The four questions that pick the row (say these, not a favorite):**
1. **How often do they actually collide?** Rare → optimistic (pay on conflict); constant → the
   hot-ROW problem, and no lock fixes it (H18: sequence the crowd — waiting room).
2. **Is the critical section local or does it cross a network?** Local/bounded → row locks are
   fine (outbox); network I/O inside → NEVER hold row locks (lease the TICK instead — the
   walk-16 lease-vs-row-claims boundary, the senior beat of this card).
3. **What happens when the holder dies?** `@Version` holds nothing; SETNX/lease self-free by
   TTL; SKIP-LOCKED frees on tx rollback; a CAS'd status row needs the SWEEP to re-arm it —
   every control must name its crash story or it's a deadlock design.
4. **Is the lock the correctness or the optimization?** The house rule: idempotency/state
   machines are CORRECTNESS; most locks only suppress duplicate WORK (lease) or duplicate SPEND
   (dedup). The two-tier seat defense says it perfectly: SETNX is the UX (fast refusal),
   `@Version` is the LAW (oversell impossible even if Redis lies).

**Trap-Q:** *"why not synchronized/a mutex on the booking method?"* — one JVM's mutex is invisible
to replica #2; the moment you scale past one process the only shared referee is the datastore
(or a distributed lock service, which you now have to operate). Concurrency control belongs where
the shared state lives.

---

### Card 18 — "Design a parking lot" (§3-14 walk 102 — the machine-coding classic, answered with this repo's patterns)

*The Shrayansh/machine-coding staple. It LOOKS like an OOP modeling quiz; what's actually graded
is whether your design survives the interviewer's five extension probes without surgery. Every
move below is a pattern this repo shipped in anger — say the bridge out loud.*

**The entities (5 minutes, no gold-plating):** `ParkingLot → Floor → Spot(type, state)`;
`Vehicle(type)`; `Ticket(id, spot, entry time, state)`; `Gate`. Enums for spot/vehicle types
(compile-time safety — the Seat-entity lesson). Resist modeling the universe: no payments
gateway, no cameras, until asked (§3-7 in the interview room).

**The four design decisions that carry the interview:**
1. **Spot allocation = a Strategy.** `SpotAssignmentStrategy` interface (nearest-to-gate /
   random / cheapest-first); the lot takes one in its constructor. The probe it survives:
   "allocate EV spots with chargers first" = a new strategy class, zero edits elsewhere —
   the PaymentGateway-adapter/EventBus move (open for extension, closed for surgery).
2. **Ticket is a STATE MACHINE, not a struct.** `ACTIVE → PAID → EXITED`, named transitions
   only, terminal-sticky, illegal transition throws actionably (Card 10's whole discipline —
   "exit without payment" must be unconstructible, the dispute-gate instinct). The probe:
   "lost ticket?" → a named transition with its own fee policy, not a special-case if.
3. **Pricing = Strategy #2, chosen by a Factory.** Hourly / flat / day-cap per vehicle type;
   the factory maps type → policy (payment-service's gateway factory, verbatim). The probe:
   "weekend surge pricing" = compose a decorator over the base policy (LedgerRecordingGateway's
   move — wrap, don't edit).
4. **The spot-assignment RACE is the real question.** Two cars, one spot, two gate threads —
   this is Card 17 wearing a parking hat: in ONE process, the spot's state flip is a
   synchronized/CAS section; multi-gate-multi-process, the referee moves to the datastore
   (`@Version` on Spot = the seat-booking defense, literally). Say the two-tier answer:
   fast in-memory check (UX) + atomic claim (LAW) — interviewers who've read your resume
   will hear the BookMyShow echo, which is the point.

**What they grade that candidates miss:** display board = a VIEW over spot state (don't maintain
a second counter that can drift — derive it, the walk-55 scrape-time-derived-gauge rule);
capacity-full = an honest 429-shaped refusal at the GATE, not an exception from deep inside;
ids = Card 15 (ticket id client-visible UUID-ish, spot id internal sequence — unique-for-WHOM).

**Trap-Q:** *"make it work for 10 lots across the city"* — that's not more OOP, that's H22 rung 2:
the lot becomes a service with its spot state in a shared store, allocation strategies unchanged
(the seam holds), and cross-lot search is a read-path/aggregation problem (H9), not a lock problem
— one lot never locks another's spots.

---

### Card 19 — "Design Splitwise" (§3-14 walk 108 — the money-ledger machine-coding staple)

*The Shrayansh list's other classic. It looks like an OOP exercise about groups and expenses;
it's actually an append-only MONEY LEDGER with derived views — which this repo has strong opinions
about. Get the data model right and the OOP falls out; get it wrong and no pattern saves you.*

**The load-bearing decision — balances are DERIVED, never stored as truth:**
the source of truth is the append-only `expenses` log (who paid, how much, split HOW, among whom);
`balance(A,B)` is a fold over it. Storing running balances as the primary record is the dual-write
bug wearing a wallet: every expense would have to atomically update N balances, and any drift is
unauditable. (The walk-55 rule — derive the gauge, don't maintain a counter that can lie — and
`webhook_events`/`llm_calls`' append-only discipline.) Cache the fold per group if hot; the cache
is Card 4's problem, invalidated by append.

**The split strategies (the expected OOP beat):** `SplitStrategy` interface — EQUAL / EXACT /
PERCENT / SHARES; validation lives IN the strategy (exact parts must sum to the total, percents to
100 — refuse at the door, walk-1 style). The probe it survives: "add an adjustment/itemized
split" = new class. The paise problem said unprompted: **store minor units (int), never float**,
and the remainder after integer division is ASSIGNED deterministically (e.g. payer eats it, or
round-robin by member order) — "₹100/3" must produce 34/33/33 by a RULE, not by accident. That
determinism is what makes the ledger re-foldable (same log → same balances, always).

**Idempotency + concurrency (where seniors separate):** expense ids are CLIENT-minted (Card 15 —
only the retrier knows "same attempt"; a double-tapped "add expense" must not double the debt);
two members adding expenses concurrently is FINE by construction (append-only log, no row
contention — say why the hard problem of Card 17 simply doesn't arise); editing/deleting an
expense = a compensating ENTRY (reversal + corrected), never a destructive UPDATE — the money
log is immutable for the same reason payment states are terminal-sticky (auditability; the P6
agent_steps rule).

**Debt simplification (the DSA cameo):** net each member to one number (fold), then settle
creditors against debtors (two heaps / sorted two-pointer) — minimizes TRANSFERS, not graph
edges; optimal edge-minimization is NP-hard, say it and decline it (§3-7 in algorithm form). Name
the greedy: largest creditor ↔ largest debtor, one of them zeroes out per step → ≤ n−1 transfers.

**Trap-Q:** *"group balances look wrong after a concurrent edit — debug it."* — the ledger makes
this answerable: re-fold from the log and diff against the cached view (the walk-27
reconciliation shape — truth vs derived, report the divergence); if the LOG is wrong, the bug is
at the one door that writes it. A stored-balance design has no such ground truth to re-fold.

---

### Card 20 — "Design a logging framework" (§3-14 walk 113 — the machine-coding question this repo has a SCAR from)

*A Shrayansh-list LLD staple, and the one card where a repo war story (bug-bank #3) IS the design
lesson. The naive answer is `log(level, msg) → println`. The real design is a RECORD moving
through a pipeline of independently-pluggable stages — and knowing which stage owns what is
exactly where production bugs live.*

**The pipeline (each box an interface):**
`Logger (named, hierarchical) → [level gate] → LogRecord → [filters] → Appenders/Handlers
(console/file/HTTP) → [formatter per appender]`
- **Logger** is a lightweight named handle (`a.b.c` hierarchy, children inherit config);
  loggers are cheap, appenders are resources.
- **LogRecord** is the data object: timestamp, level, logger name, message+args (deferred
  formatting!), thread, and CONTEXT (below). Records are immutable once created — many
  appenders may consume one record concurrently.
- **Appender = Strategy** (where bytes go); **Formatter = Strategy #2** (what bytes look like);
  one record → N appenders, each with its own format. The probe it survives: "add JSON output
  for the log shipper" = new formatter, nothing else moves.

**The five decisions that separate seniors:**
1. **Propagation semantics — THE scar (bug-bank #3):** a record minted on `a.b.c` propagates up
   the HANDLER chain; logger-level filters on an ancestor never see it. Design rule: anything
   that must touch EVERY record (correlation id injection, PII masking) attaches at the
   HANDLER/appender layer, "the layer every record is guaranteed to pass through." Say the
   live-caught version: correlation ids silently absent from child-module lines.
2. **Context propagation:** MDC / `ContextVar` — per-request metadata (correlation id, key hash)
   rides thread/task-local state, injected into the record at emit time. The cross-boundary
   trap: a scheduler/executor hop LOSES it unless explicitly carried (the ticketing
   MDC-across-scheduled-boundary fix) — name the decorator-that-copies-context solution.
3. **Deferred formatting + level gate FIRST:** `log.debug("state={}", obj)` must cost ~nothing
   when DEBUG is off — gate before formatting, parameterized messages over string concat
   (candidates who concatenate have never paid for logging on a hot path).
4. **Async logging names its LOSS POLICY:** a bounded queue + writer thread keeps the hot path
   fast, and then the queue FILLS — block (latency bleeds into the app), drop-oldest, or
   drop-with-counter. The repo's posture: observability writes are non-fatal and SAY SO
   (Card 9's `llm_calls` rule; the dropped-records counter is the walk-55 "-1 not 0" honesty —
   a silent drop is a lying log).
5. **Reentrancy + failure:** the framework must never recurse into itself (an appender error
   logged through the same pipeline = stack overflow at 3am) — appender failures go to a
   last-resort stderr, rate-limited; and the logging lock must never be held across the WRITE
   (serialize record creation, not I/O).

**Trap-Q:** *"why not just use SLF4J/log4j?"* — in prod you DO (§3-7; this repo rides stdlib
logging + structlog-style lines). The interview builds it to test whether you know what you're
buying: facade-vs-implementation (the Micrometer/Facade row), and the parts you'll still own
even with log4j — context propagation across executors, the loss policy, and WHERE the
cross-cutting filter attaches. The scar transfers; the library doesn't carry it for you.

---

### Card 21 — "In-memory KV store with transactions" (§3-14 walk 119 — the live-coding classic: BEGIN/COMMIT/ROLLBACK, nested)

*A 30–45-minute live-coding staple (get/set/delete + nested transactions). It's really a question
about ONE data-structure decision, and the wrong choice works perfectly until the interviewer
says "now make COUNT O(1)" or "a million sets inside one transaction."*

**The decision — two designs, know both and pick out loud:**
- **A) Stack of full-map snapshots:** `begin` = copy the whole map. Trivially correct, O(1)
  rollback — and O(size) MEMORY per begin: a million-key store with 3 nested begins = 4 copies.
  Say it as the honest rung-1 ("correct first"), then name its killer.
- **B) Stack of UNDO logs (the answer):** `begin` pushes an empty layer; every first-touch of a
  key IN THIS LAYER records its PRIOR value (or a tombstone-for-absent marker) — later touches
  of the same key record nothing (the earliest prior is the one rollback needs). `rollback` =
  replay the top layer's undo entries; `commit` = **merge the top layer's undo entries into the
  parent, parent's existing entries WIN** (the parent already knows the older prior — the
  subtle line everyone gets wrong). Memory ∝ keys TOUCHED, not store size.

**The traps interviewers fish for:**
1. **Delete-then-rollback:** the undo entry must distinguish "key existed with value v" from
   "key was ABSENT" — a null-means-absent hack breaks the moment null is a legal value; use an
   explicit absent-marker (the Card 9 honest-omission instinct: absent ≠ empty).
2. **Commit of a nested tx is NOT a write to the store** — it only promotes undo info upward;
   the live map was mutated all along (reads see uncommitted-in-this-session writes — say that
   this is a SINGLE-session model, not isolation).
3. **COUNT/aggregates in O(1):** maintain the counter transactionally — it needs its own undo
   entries, which falls out free if the counter is just another key (the derive-or-make-it-
   transactional fork; a counter outside the undo discipline drifts on rollback — the Card 19
   stored-balance bug in miniature).
4. **ROLLBACK/COMMIT with no open transaction** = an explicit error, not a no-op (illegal
   transition throws actionably — Card 10's rule).

**The repo bridge (say it, it's the senior close):** this undo-log design IS how real engines
think — the layers are a WAL run backwards; "parent's entry wins on merge" is the same
earliest-state-is-truth rule as replaying an outbox from the first unpublished row. And the
single-session honesty — no concurrency claimed, none accidentally implied — is the Card 17
question answered by DECLINING it ("multi-session needs real isolation levels; that's a
different design, and here's its first fork: lock-based vs MVCC").

**Trap-Q:** *"support multiple concurrent sessions?"* — don't bolt a mutex on and call it done:
a global lock serializes everything (correct, slow, say the cost); per-session transactions over
a shared map need MVCC-style versioning or 2PL — name the fork, pick one ONLY if asked to build
it (§3-7 under interview pressure: scope honestly, don't improvise an isolation level).

---

### Card 22 — "Evolve the schema under a live system" (§3-14 walk 125 — the migration discipline, both stacks shipped)

**The question behind the question:** "add a column" is trivial; the interviewer is asking *what
happens to the rows, the replicas, and the rollback while you do it*. The answer is a discipline,
not a DDL statement — and this repo ships it twice, at two deliberately different weights:

1. **Flyway (ticketing, §3-10) — the heavy, ordered, audited rung.** Versioned files
   (`V<N>__desc.sql`), `ddl-auto: validate` so Hibernate can never silently "fix" the schema
   (Bug 7: a NOT-NULL column skipped on a populated table), `baseline-on-migrate` to adopt
   already-populated volumes. The rule that carries the card: **never edit a shipped migration —
   append a new one.** History is append-only because every copy of the DB must replay to the
   same terminal state.
2. **`db._ensure_column` (narration, walk 122) — the honest lightweight rung.** A guarded,
   idempotent, ADDITIVE-ONLY `ALTER TABLE` behind a PRAGMA check — SQLite's mini-Flyway. Right
   because the constraints differ: single process, SQLite, nullable columns only. Say the
   boundary out loud: the moment you need NOT-NULL + backfill, renames, or multiple writers,
   you've outgrown it — that's rung 1's job.

**The five probes and their one-line answers:**
- *Existing rows?* New columns arrive NULLABLE (walk 125's `prompt_version` = honest "unknown
  provenance", never a fake default); NOT-NULL comes later, after a backfill, as its own step.
- *Zero-downtime?* **Expand → migrate → contract** (H17): add the new column, ship code that
  writes both/reads either, backfill, then drop the old — each step independently deployable
  AND reversible; both app versions must tolerate the schema between steps.
- *Rollback?* You roll back CODE, not schema — down-migrations lie once real writes landed
  (dropping a column destroys data the new code wrote). Additive-only expand steps make
  code-rollback safe by construction.
- *Who runs it?* The migration runs ONCE fleet-wide (Flyway's lock / compose's one schema owner,
  P8 D3) — two replicas racing the same ALTER is the scheduler_locks problem in DDL clothes.
- *How do you know it ran?* `validate` fails loudly on drift (RUNBOOK row: "Flyway
  validate-fails-loudly"); the schema version is as much a deploy artifact as the git sha
  (`/ops/version` discipline applied to the DB).

**Repo echo that makes it GenAI-shaped:** walk 125 used the new column the same walk it was
added — `prompt_version` stamped on enrichment rows so the semantic cache can refuse answers
produced under an edited template. Schema evolution isn't plumbing; it's how a versioned-artifact
discipline (prompts, walk 122) reaches the data layer.

**Trap-Q:** *"why not `ddl-auto: update` — it's automatic?"* — automatic is the problem: it
diffs entities against the live schema and applies whatever it infers, silently skips what it
can't (Bug 7), keeps no history, and can't be reviewed. A migration is a COMMIT against the
database; you wouldn't let a tool auto-commit inferred code.

---

### Card 23 — "Design a bulk/batch endpoint" (§3-14 walk 130 — the partial-success contract)

**The question behind the question:** "add a batch version of your API" sounds like a for-loop.
What's actually being probed is the CONTRACT: what does the caller get when item 7 of 50 fails?
The repo's `/enrich` batch path shipped every load-bearing answer:

1. **Partial success is the contract, not an accident.** All-or-nothing is right for a money
   transfer (atomicity is the product); for independent items it's hostage-taking — one bad
   narration shouldn't torch 49 paid results. So: the response mirrors the request positionally,
   each item carrying its own result OR its own failure class (`InvalidNarration`), and the HTTP
   status is 200-with-per-item-outcomes ("207 semantics"). Say the fork out loud: batch-atomic
   vs batch-independent is a PRODUCT decision, and mixing them (fail some, roll back others) is
   the only wrong answer.
2. **Per-item validation runs through the SAME gates as the single door.** Walk 2's caught
   loophole is the card's war story: single `/enrich` capped narration length via its request
   model, but batch items never passed through it — 50 oversized items were each a legal paid
   LLM call. Rule: shared module constants (`MIN/MAX_NARRATION_CHARS`) read by BOTH doors, and
   the batch judges the NORMALIZED text. Two doors with one gate, or the second door is a hole.
3. **In-batch dedup before the loop.** N identical lines = 1 LLM call, result replicated to
   duplicates, response still echoes each item's RAW input, and a `deduped` counter makes the
   saving observable (walk 1). Identity = the normalized text — same canonical-key move as #9.
4. **A batch holds ONE admission slot, not N.** Load-shed charges the batch one in-flight slot
   (H4) — else a 50-item batch counts as 50 users and honest bulk callers get shed first. But
   the PRICED resource (LLM quota) is still charged per unique item — admission and spend are
   different meters.
5. **Know where batch ENDS and a queue begins.** Batch = synchronous, caller waits, bounded
   count; past that boundary the honest answer is 202 + job rows (P4's async ingest IS the next
   rung). The boundary question to ask the interviewer: "can the caller hold a connection for
   the whole batch, and is the batch size bounded by contract?"

**Flagged honestly (and probed in interviews):** per-item idempotency keys don't exist here —
the `Idempotency-Key` header covers the whole batch body (H3's deliberate no-per-item-keys
call). Retrying a PARTIALLY failed batch therefore re-sends successes too; dedup absorbs the
cost but the contract is coarser than Stripe's per-item keys. Name it as the next rung, with
its cost (a key column per item + a very different replay matrix).

**Trap-Q:** *"why not just let clients call the single endpoint 50 times?"* — they will, and
50 HTTP round-trips + 50 auth checks + 50 limiter hits is strictly worse for everyone; the
batch door exists to make the CHEAP parts (transport, auth, admission) amortized while keeping
the EXPENSIVE part (per-item spend) identical — if your batch endpoint doesn't change that
cost shape, it's a for-loop with a marketing name.

---

### Card 24 — "Design the output contract for an unreliable extractor" (§3-14 walk 136 — schema as incentive design)

**The setup:** a producer that is *probabilistic* (an LLM, an OCR engine, a fuzzy parser) fills
your typed contract. The naive instinct — "make every field required so consumers always get
complete data" — is the bug: **a required field is an ORDER to produce a value**, and a
generative producer under orders INVENTS one (the PhantomFill result: under required-field
schemas, models hit ~100% fabrication on unanswerable inputs; the instruction "don't guess"
alone fixes nothing, because the schema outranks the prose). Shipped anchor:
`TransactionEnrichment` in `narration-enrichment/models.py` + the walk-136 check in `service.py`.

**The five decisions:**
1. **Nullable-with-semantics beats required.** `merchant_evidence: str | None` where null is
   DOCUMENTED as "nothing in the input names a merchant" — the sanctioned escape hatch. A
   contract that gives the producer no legal way to say "I don't know" has *chosen* fabrication.
2. **Null beats a sentinel string.** An `"unknown"` sentinel leaks into every downstream GROUP
   BY as a fake entity (walk-5's insights would mint an "unknown" payee with a subscription
   cadence); SQL/code filter null for free. Sentinels are contract debt wearing a convenience.
3. **Self-reported confidence is untrusted input.** The producer grades its own homework, so
   the contract includes a CHECKABLE claim — an evidence field holding the verbatim source
   substring — and the consumer-side code verifies it (`evidence.lower() in input.lower()`).
   Contradicted evidence ⇒ drop the fake quote + cap confidence in CODE
   (`UNVERIFIED_MERCHANT_CONFIDENCE_CAP`, the walk-10 arithmetic-never-delegated rule).
4. **Asymmetric punishment.** Missing evidence is logged, never punished — punishing absence
   teaches the producer to always quote *something*, the exact opposite incentive. Only
   PROVIDED-and-false evidence is demoted. (Incentive design, not just validation.)
5. **Evolve additive-nullable-first** (Card 22's rule) — the new field defaulted to None, so
   every stored replay, cache-rebuilt row and old constructor stayed valid unchanged, and the
   prompt edit that asks for the field bumped `prompt_version` → busted the semantic cache
   exactly as walk-125 designed.

**The probes:** "why not validate merchant against a known-merchants list?" (that's entity
resolution — a curated map is the named upgrade (walk 9), a fuzzy check would mint false
confidence); "where does the check run?" (ONCE, in the service, before anything reads
confidence — persistence, response, and the shadow compare all see the corrected object);
"does this cost anything?" (one substring scan — the grounding effect comes free with it).

**Trap-Q:** *"shouldn't the schema just reject a null merchant so clients can rely on it?"* —
completeness-by-force is fabrication-by-schema: the client "relies" on a value that was never
in the input. A nullable field with honest semantics is a stronger contract than a required
field with invented content — **the contract's job is to make the truth expressible, not to
make the data look complete.**

---

### Card 25 — "Design a crash-safe agent executor" (walks 157/183 — the 2026 agent-loop staple)

The question behind it: *"an LLM loop that calls tools — now make it survive a kill -9 at any
line."* Five decisions, each one a probe interviewers run:

1. **Checkpoint-then-execute.** The decided action is PERSISTED before it runs; the
   observation lands after. A row with a NULL observation is therefore a precise crash
   marker: "decided, may not have acted." Resume re-executes through the same one door —
   safe because tool side effects are idempotent (at-least-once + idempotency = the outbox
   lesson wearing an agent hat). Anchor: `deep-research/executor.py`.
2. **The trail IS the memory.** The prompt is REBUILT from persisted steps every call —
   no in-process conversation state, so a resumed executor and a never-crashed one are
   indistinguishable. Corollary (walk 183): what the model RE-READS is a view — old
   observations clear to an excerpt + honest marker; the DB keeps every byte. Clearing the
   prompt ≠ clearing the memory.
3. **Safe default under garbage.** The reply schema's default action is `finish_task` —
   a garbled/truncated/hostile reply can terminate a task but can never BECOME a tool call.
   (Probe: "what if the model returns half a JSON?" — nothing executes, by construction.)
4. **Single-writer resume.** Two resumers racing = duplicate spend + an interleaved trail.
   CAS-claim an `executor_token`; the loser is refused at zero spend. Takeover is an explicit
   `steal` — deliberately NOT a time-lease (no clock skew, no "how long is dead?" guess);
   a stolen executor stops within one step via a per-step ownership recheck against the DB,
   not the identity map. (Probe: "why not a lease like your scheduler locks?" — the janitor
   tick is retried work; an agent run is EXPENSIVE work where a false takeover double-spends.)
5. **Budgets are code, not prompt text.** Every LLM call / fetch passes a CAS reserve BEFORE
   the provider is touched; exhaustion finalizes gracefully. "Call the tool at most N times"
   in a prompt is a request; a WHERE clause is a law.

**Trap-Q:** *"Why not just make the whole loop a DB transaction?"* — the loop contains
network I/O (LLM, tools); a transaction held across network calls is the lock-timeout storm
from walk 16's lesson. Commit small (one step), resume precise (the NULL marker) — the
checkpoint cadence IS the transaction boundary design.

**One-liner:** *"Kill it anywhere; it resumes at zero re-spend, refuses a second resumer,
and a garbage reply can end a task but never fire a tool."*

### Card 26 — "Design a distributed lock / lease service" (walk 204 — five shipped lease shapes + the fencing-token beat)

**The question behind the question:** do you know that a distributed "lock" cannot actually
guarantee mutual exclusion on its own — and what you add to make that honest? The repo has
FIVE shipped lease shapes; the card is the decision tree between them plus the one beat
none of them needed yet (fencing tokens) said out loud.

**Step 1 — lease, never lock.** A lock with no expiry + a crashed holder = a permanently
wedged system; the first design decision is always a LEASE (expiry is the crash story).
That immediately buys the first trap: expiry needs a CLOCK — whose?
- `scheduler_locks` (ticketing w16): ONE atomic upsert `INSERT … ON CONFLICT … WHERE
  locked_until <= now()` — **the DB's `now()` on both branches, so replica clock skew is
  irrelevant**. The clock lives where the state lives.
- Redis `SETNX … PX` (seat hold, single-flight fill lock, waiting-room pass): Redis TIME is
  the single clock, TTL is the lease.

**Step 2 — the four shipped shapes, picked by what the critical section DOES:**

| Shape (shipped) | Critical section | Why this shape |
|---|---|---|
| SETNX + TTL (seat hold) | User-facing reservation, UX-scale seconds | Cheap, self-expiring; correctness is NOT here — `@Version` in the DB is the LAW (two-tier) |
| Leased tick (`scheduler_locks`, 55s < 60s tick) | Janitor sweep that makes HTTP calls per row | Holding ROW locks across network I/O invites lock-timeout storms — lease the TICK, keep actions idempotent |
| SKIP-LOCKED row claim (outbox) | In-process, bounded batch, no network inside the tx | The DB row lock IS the lease; crash = rollback frees instantly — no timer needed |
| Explicit steal (`executor_token`, deep-research P4) | A PRICED agent run a human may resume | Deliberately NOT a time-lease: no timeout guess, no clock skew debate — takeover is an OPERATOR decision (`--steal`), and per-step ownership recheck stops a stolen executor within one step |

The senior beat is the FOURTH row: sometimes the right lease duration is "never — ask a
human," because a wrong auto-expiry either double-runs a priced workload or strands it.

**Step 3 — fencing tokens (the beat the interviewer is fishing for).** Any lease has the
GC-pause / stop-the-world hole: holder pauses past expiry, lease moves on, the OLD holder
wakes and writes, believing it still holds the lock. Expiry alone cannot fix this — the
fix is a **monotonically increasing token issued with every grant, checked by the RESOURCE
on every write** ("reject any token older than the newest seen"). The write target becomes
the last line of defense, not the lock service. The repo never needed a separate token
because every protected write is already CAS-shaped — `WHERE status = 'QUEUED'`,
`@Version`, `WHERE executor_token = :mine` — **a CAS predicate IS a fencing check folded
into the write**. Say that sentence; it's the whole card.

**Step 4 — what the service itself needs** (if they push to "now build mini-Chubby"):
grant = atomic CAS on (name, holder, expiry, **token++**); renew = same CAS guarded by
holder+token; release = best-effort (expiry is the real cleanup); reads of "who holds it"
are advisory only (stale the moment they return). Availability fork named honestly:
DB-backed (simple, single-region, the shipped rung) vs consensus-backed
(ZooKeeper/etcd — buy it, never build it in an interview answer; §3-7 at system scale).

**Trap-Q:** *"Redis SETNX is my lock service, done?"* — Three holes to name: (1) no fencing
token → the GC-pause write-after-expiry hole unless every consumer write is CAS-shaped;
(2) single Redis = the lock's availability is your system's availability (and Redlock's
multi-node answer has its own clock-assumption controversy — name the debate, don't
relitigate it); (3) fail-posture per USE: an abuse-guard lease fails OPEN (w19 rate
limiter), a correctness lease fails CLOSED (skip the tick — w16's sweeps).

**One-liner:** *"Expiry is the crash story, the resource's own CAS is the fencing story,
and the clock must live where the state lives — a lease service that can't say those three
sentences is a deadlock generator with an API."*

## LLD fundamentals to keep sharp (backlog — one card per walk)
- ~~SOLID with a repo example per letter~~ ✅ → Card 6 above.
- ~~Composition-over-inheritance example from the repo~~ ✅ → Card 6 above (LedgerRecordingGateway story).
- ~~"How do you make this testable?" — the mocked `PlatformTransactionManager` / injectable-clock tricks.~~ ✅ → Card 12 above (the five seams).
- ~~Concurrency LLD: optimistic (`@Version`) vs pessimistic vs Redis SETNX (ticketing Week 1).~~ ✅ → Card 17 above (the six-control decision table).
- ~~**ConcurrentHashMap internals** (MobiKwik signal 2026-10-25)~~ ✅ → Card 1 above.
- ~~**LRU cache, O(1) get+put** (MobiKwik signal)~~ ✅ → solved as DSA deposit #1, [`dsa/design/LRUCache.java`](dsa/design/LRUCache.java) (hand-rolled + run-verified; `LinkedHashMap(accessOrder=true)`/Caffeine named as the production twins). Repo echo: P3 chat memory-cap (N=6) + the semantic-cache backlog in `GENAI.md`.

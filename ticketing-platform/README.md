# ticketing-platform

A District/BookMyShow-style event ticketing & seat-booking system, built as
5-7 microservices, introduced gradually. Full phase map and rationale live
in `Jarvis_Architect_Path.md` one level up — this README only covers what
exists so far: **Phase 0 / Week 1 — `inventory-service`**.

The soul of this project is **concurrency + overselling prevention**: 500
people can watch the same seat, but exactly one of them gets it, a failed
payment auto-frees it, and nothing ever double-books. Everything else
(AWS services, other microservices, messaging) is introduced only when
`inventory-service` genuinely needs it — never "because it exists."

## Week 1 goal

`inventory-service` running locally, senior-grade, with
**concurrency-safe seat holds**. Oversell impossible. One service, done
excellently, before Phase 1 adds anything else.

## Seat / hold data model (Day 1 design)

Two different stores for two different lifetimes, on purpose:

- **Postgres — `Seat`** (durable, source of truth for what exists):
  `id`, `show_id`, `seat_number`, `status` (`AVAILABLE` / `HELD` /
  `BOOKED`), `version` (optimistic-lock column, `@Version`). A seat's
  *existence* and its *confirmed* state must survive a restart — this is
  not something that's ever allowed to just disappear.
- **Redis — hold token** (ephemeral, meant to expire): key
  `hold:{seatId}`, value = a hold token / user reference, **TTL 5
  minutes**. A hold is deliberately *not* durable — if Redis restarts and
  loses an in-flight hold, the correct behavior is "seat becomes
  available again," not "seat is stuck." That's why `docker-compose.yml`
  gives Postgres a volume and gives Redis none — the missing volume is
  the design decision, not an oversight.

## Hold → confirm flow (the money flow this proves)

```
Client                 inventory-service              Postgres        Redis
  │  POST /hold               │                            │             │
  │──────────────────────────►│                            │             │
  │                            │  SETNX hold:{seatId} TTL=5m │             │
  │                            │───────────────────────────────────────►│
  │                            │        already held? ──────────────────│
  │                            │◄───────────────────────────────────────│
  │                            │  if free: UPDATE seat SET status=HELD  │
  │                            │  WHERE id=? AND version=?  (optimistic) │
  │                            │───────────────────────────►│             │
  │                            │  version mismatch = someone else won it│
  │  200 {holdToken}  or  409  │◄───────────────────────────│             │
  │◄──────────────────────────│                            │             │
```

Two concurrent holds on the *same* seat: exactly one succeeds with 200,
the other gets a clean `409 Conflict` from the version mismatch — never a
crash, never both succeeding. This is Day 5's failure experiment, and
it's the thing to actually demonstrate in an interview, not just describe.

If the holder never pays, the Redis key's TTL expires on its own — no
cleanup job needed for the common case. (What happens to the Postgres
`HELD` row when that happens is a real open question for Day 3 — a naive
version would need a reconciliation path so a seat doesn't stay `HELD`
forever just because Redis alone expired.)

`POST /shows/{showId}/seats/{seatId}/confirm` represents the already-successful
payment callback for this phase. Only the current hold owner can confirm; it
durably transitions `HELD` to `BOOKED`, records that owner for safe duplicate
callbacks, and removes the temporary Redis key. Payment processing itself is
deliberately not invented inside inventory-service yet: that becomes a separate
boundary when a payment service is introduced.

## Run locally

Everything, one command (Day 4 — Postgres, Redis, and the service itself):

```bash
cp .env.example .env
docker compose up --build
curl http://localhost:8081/actuator/health
```

Or, for a faster inner dev loop while iterating on the service (rebuild +
restart via `./mvnw` instead of a Docker image rebuild each time):

```bash
cp .env.example .env
docker compose up -d postgres redis
cd inventory-service
./mvnw spring-boot:run
```

## Test

```bash
cd inventory-service
./mvnw test
```

Uses Testcontainers for both Postgres and Redis in the test suite —
deliberately not H2 or an embedded Redis fake. The entire point of Week 1
is proving real concurrency behavior; a convenience substitute could
easily hide the exact race condition this project exists to prevent.

## Day-by-day log

- **Day 1** — read `Jarvis_Architect_Path.md`, designed the seat/hold data
  model and the hold→confirm flow above, and stood up the repo skeleton:
  Maven/Spring Boot 3.4.3 project, `docker-compose.yml` (Postgres +
  Redis, Postgres volume-backed / Redis intentionally not), `.env.example`,
  and a Testcontainers-backed context-load test proving the skeleton
  boots against real Postgres + Redis before any entity code exists.
- **Day 2** — `Seat` entity (`@Version`, unique `(show_id, seat_number)`
  constraint), `SeatRepository`, `SeatService`, and
  `GET /shows/{showId}/seats/availability`, following the exact
  controller/service/repository/dto layering already used in
  `GenAiBackend/backend`. A `SeatSeedConfig` (same pattern as that
  project's `ProductSeedConfig`) seeds 10 demo seats for show 1 on
  startup, standing in for catalog-service until Phase 2. Verified live
  with 7 tests: a `@DataJpaTest` + Testcontainers-Postgres suite
  (`replace = NONE`, so it can't silently fall back to H2) covering
  show-scoped queries, the unique constraint, and that a new seat gets a
  version assigned on insert; a `@WebMvcTest` slice proving the
  `/availability` response never leaks the internal `version` field.
  Deliberately did **not** try to prove optimistic-lock failure here —
  within one JPA persistence context, two `findById()` calls for the
  same row return the *same* managed instance, so there's no staleness
  to reproduce without real concurrency. That proof is Day 5's job.
- **Day 3** — `HoldService`: `POST /hold` and `POST /release`, backed by
  Redis (`SETNX ... EX 300` via `StringRedisTemplate.setIfAbsent`) *and*
  Postgres's `@Version` together — neither store is trusted alone. Redis
  is the fast TTL-backed mutual-exclusion check that lets an abandoned
  hold self-heal with no cleanup job; Postgres's optimistic lock is the
  actual correctness guarantee, since Redis alone can't protect the seat
  row from an unrelated write path. If the Postgres step fails after
  Redis already granted the key, the key is deleted as a compensating
  action — a Redis lock must never outlive the Postgres state it was
  supposed to protect. Hold is idempotent for retries by the same
  `holderId` (LLD requirement); release is idempotent by design (no
  active hold is a no-op, not an error) and refuses to un-book a seat
  that became `BOOKED` while it was held. Global exception handling
  (`GlobalExceptionHandler`, RFC 7807 `ProblemDetail`) added, matching
  `GenAiBackend/backend`'s exact pattern: `ResourceNotFoundException`→404,
  `ConflictException`→409, `ForbiddenException`→403 (new — distinct from
  409: the resource is fine, you just don't hold it),
  `OptimisticLockingFailureException`→409. Also closes a gap this README
  flagged as open back on Day 1: `HoldReconciliationService` runs a
  `@Scheduled` sweep (polling, deliberately not Redis keyspace-notification
  pub/sub — a missed pub/sub event during an app restart would leak a
  seat stuck `HELD` forever, a periodic sweep self-heals even after a
  missed one) that finds `HELD` seats whose Redis key has already expired
  and reverts them, so the Week 1 DoD line "Redis TTL hold expires
  correctly (seat free)" is actually true, not just "the Redis key is
  gone." 26 tests total now — 10 new in `HoldServiceTest` against real
  Postgres **and** Redis together (the one place a fake of either store
  would hide the exact coordination bug this class exists to prevent), 6
  new in a `HoldControllerTest` slice for the HTTP/exception-mapping
  contract, 3 new in `HoldReconciliationServiceTest`.
  Two real bugs surfaced live while building this, both honestly worth
  recording: (1) adding `@Scheduled` meant every `@SpringBootTest` in the
  suite now had a live background scheduler that could fire after that
  test class's own Testcontainers were already torn down — caught as a
  "Connection refused" error in an otherwise-passing run; fixed by gating
  the reconciliation bean behind `inventory.reconciliation.enabled`,
  off by default in tests, re-enabled only where a test actually needs
  it. (2) the first fix attempt used a `src/test/resources/application.yml`
  to set that one property — same filename as the main config, which
  Spring Boot resolves to exactly *one* classpath resource, so it
  silently replaced the whole main config instead of layering onto it
  (`ddl-auto` and everything else vanished, breaking tests that had
  nothing to do with reconciliation). Fixed by using a profile-specific
  `application-test.yml` + `@ActiveProfiles("test")` instead, which
  correctly merges. A stale copy of the first, wrong file lingering in
  `target/test-classes/` after a non-clean rebuild reproduced the same
  failure a third time before `mvn clean test` cleared it — a reminder
  that "it's fixed in source" isn't the same as "it's fixed on disk."
- **Day 4** — `CorrelationIdFilter` fills in the `%X{correlationId:-none}`
  slot the logging pattern has shown since Day 1: reuses an incoming
  `X-Correlation-Id` header if present, generates one otherwise, puts it
  in MDC for the life of the request, and clears it in a `finally` (Tomcat
  reuses worker threads across requests — leaving it set would leak one
  request's id into the next one on the same thread). `InventoryProperties`
  (`@ConfigurationProperties`) replaces the hardcoded 5-minute hold TTL
  constant with `inventory.hold.ttl-seconds` — deliberately scoped to just
  that value, since reconciliation's `enabled`/`interval-ms` are read by
  `@ConditionalOnProperty`/`@Scheduled` directly (framework annotations
  evaluated before any properties bean exists to inject; wrapping them in
  `InventoryProperties` too would just be a second, unused way to read
  the same property). Actuator added, `/actuator/health` only exposed
  (not the full surface — no auth in front of it yet). Closes the Week 1
  DoD line "Docker Compose up → sab chalta hai ek command se" for real:
  a multi-stage `Dockerfile` (dependency layer cached separately from app
  code, same principle as narration-enrichment's) and `inventory-service`
  added to `docker-compose.yml`, `depends_on: condition: service_healthy`
  on both Postgres and Redis, healthchecked itself via
  `wget .../actuator/health`. Verified live: `docker compose up --build`
  brings up all three containers from cold with no separate `mvnw` step.
  30 tests total — 4 new in `CorrelationIdFilterTest` (MDC set during the
  chain, cleared after, cleared even when the chain throws).
- **Day 5 — the failure experiment, made repeatable, then done live too.**
  `ConcurrentHoldFailureExperimentTest` fires two real threads at the same
  seat with a `CountDownLatch` forcing them to start together, twice:
  once through the full `HoldService.hold()` flow (proving the end-to-end
  behavior), once bypassing Redis entirely and racing two threads directly
  against `SeatRepository.save()` (proving Postgres's `@Version` alone,
  independent of Redis — Day 2 explicitly deferred this exact proof since
  it needs real threads, not sequential reads in one persistence context).
  **A genuinely useful, honest finding from writing this:** in the normal
  `/hold` flow, Redis's single-threaded `SETNX` is what actually resolves
  the race in practice — one caller's key-set wins, the other gets a
  `ConflictException` before Postgres is ever touched. Postgres's
  `@Version` check is the independent, always-on safety net for any path
  that reaches it (a future service, a manual fix, a bug in the Redis
  check) — not a redundant no-op, since the second test above proves it
  holds *even with Redis completely out of the picture*.

  Then verified live, exactly as the plan asked ("2 curl in parallel"),
  against a really running instance (`docker compose up -d postgres
  redis` + `./mvnw spring-boot:run`, avoiding the heavier full container
  build this run):
  ```
  $ curl -X POST http://localhost:8081/shows/1/seats/1/hold -d '{"holderId":"user-A"}' &
  $ curl -X POST http://localhost:8081/shows/1/seats/1/hold -d '{"holderId":"user-B"}' &

  user-A -> 409 {"title":"Conflict","detail":"Seat 1 is already held by someone else"}
  user-B -> 200 {"seatId":1,"holderId":"user-B","ttlSeconds":300}
  ```
  The app's own logs for that exact pair of requests carry two different
  correlation IDs (Day 4's filter, confirmed working under real concurrent
  load, not just in its own unit test) — `90d9697e...` for the rejected
  attempt, `c164c84a...` for the granted one. `GET /shows/1/seats/availability`
  afterward confirms seat 1 as `HELD` — not a crash, not a double-hold,
  exactly one winner.
- **Weekend — `confirm`, closing the hold lifecycle.** `POST .../confirm`
  moves a seat from `HELD` to `BOOKED`, standing in for the future
  booking-service saga's "payment succeeded" step. Only the live Redis
  hold owner can confirm (`403` for anyone else, `409` if the hold already
  expired). The owner is written to Postgres (`booked_by_holder_id`)
  because the Redis key is deleted at confirmation — so a retried
  callback (response lost after commit) is recognized from the durable
  row and gets the same `200`, while anyone else gets `409`. A failed
  Redis cleanup after the Postgres write is only logged: the stale key
  expires on its own, reconciliation only frees `HELD` seats, and release
  never un-books. 40 tests total — 8 new: 6 in `HoldServiceTest` (happy
  path, idempotent retry, wrong holder, no hold, hold expired before the
  reconciliation sweep, seat already booked by someone else) and 2 in
  `HoldControllerTest`.
  **Known trade-off, not fixed yet:** the Redis key is deleted after
  `saveAndFlush` but *before* the transaction commits. If the commit
  itself failed after that, the seat would stay `HELD` with no key and
  reconciliation would free it. `@Version` still prevents a double
  booking, so this is a lost booking, not an oversell. The clean fix is
  to delete the key in an `afterCommit` callback.

## Redis walk + the integration layer (2026-11-08, Rajat's ask: "Redis ache se, scenario-basis, locally testable + React + Postman")

- **Per-client distributed rate limiter on POST /bookings (the §9/Week-8 leg, shipped).**
  `RateLimitFilter` (@Order 3, after correlation→shed) → `RedisRateLimiter` → ONE atomic Lua script
  (`redis/rate_limit_token_bucket.lua`): lazy-refill token bucket (capacity 10 burst, 2/s sustained,
  `booking.ratelimit.*`), state in REDIS so N replicas share one budget per client — in-process would
  multiply the limit by the replica count. Redis's own clock (TIME) inside the script; 429 + exact
  Retry-After from the fractional balance; **fail-OPEN** on Redis errors (abuse guard, not billing —
  the walk-14 shed still bounds damage). **Live-verified on a real local container:** burst → refusal
  with fractional balance → refill → per-client isolation → TTL self-clean (output in `REDIS_LAB.html`).
- **`REDIS_LAB.html` (new Corner Notes showcase):** the 4 Redis jobs in this platform scenario-by-scenario
  (SETNX seat locks ✅, Lua bucket ✅, cache-aside ⏳, Streams-vs-PubSub ⏳), the live drill with real
  output + copy-paste commands, and 3 interview Qs. Start Redis: `docker compose up -d redis`.
- **Postman collection (`postman/`):** all 4 services + the saga flow + idempotent-retry demo + the
  429 drill (Collection Runner recipe) + redis-cli recipes. Import both JSONs, hit Send.
- **React frontend (`frontend/`, TicketDesk):** dark SPA driving the real stack through a Vite proxy
  (no CORS anywhere — the proxy is the local API-gateway stand-in): live seat grid, saga status
  timeline (poll-don't-resubmit), outbox-fed notifications, 4-service health dots, and a ⚡ flash-sale
  button that fires 15 parallel POSTs and renders the 201/409/429/503 histogram from real status codes.
  Build verified (`npm run build`, Vite 4 — Node 16 on this machine).

- **Walk 20 — Redis Streams EventBus (the Kafka-shaped transport, shipped).** `EventBus` is now an
  INTERFACE (the seam is the design): `HttpEventBus` = Week-3's webhook, default, untouched;
  `RedisStreamEventBus` (`booking.outbox.transport=stream`) XADDs each outbox event to
  `ticketing.events` (MAXLEN ~10k, correlationId rides the entry). Notification-side
  `stream/StreamEventConsumer` (`notification.stream.enabled=true`) polls as consumer group
  `notification-service`: pass 1 re-reads its own PEL from 0 (crash recovery), pass 2 reads `>`;
  **XACK only after the idempotent `receive()` commits** (ack-first would be at-most-once); malformed
  entries park in `ticketing.events.dlq` instead of wedging the tick. At-least-once × dedup-by-event_id
  stays the correctness equation — the transport changed, the idempotent consumer didn't. Honest flags:
  no XAUTOCLAIM takeover of a dead consumer's PEL, no park-after-N-deliveries (future walks); Redis
  health check off by default in notification (optional intake must not fail /actuator/health).
  **Live-drilled on the real container** (work-split / XPENDING / PEL re-read / second-group fan-out —
  transcript in `REDIS_LAB.html` drill §3); booking Docker-free suite 16/16 + notification compile clean.
  Flip locally: `OUTBOX_TRANSPORT=stream` + `NOTIFICATION_STREAM_ENABLED=true`.
  **Walk 24 closed both flags:** each tick now opens with an **XPENDING scan** over the whole group —
  (a) **dead-consumer takeover**: another consumer's entry idle > `takeover-idle-ms` (30s ≫ the 1s
  poll, so we steal corpses, not coworkers) is XCLAIMed to this consumer and processed; `minIdleTime`
  makes racing replicas safe (one wins, the loser's claim returns empty — live-proven, drill §6);
  (b) **park-after-N**: past `max-deliveries` (5 ≈ 5s of persistent failure at one retry/tick) the
  entry is claimed, copied to `ticketing.events.dlq` with reason + delivery count, and ACKed — poison
  stops eating ticks, stays XLEN-visible, never silently dropped. DLQ growth is the one thing that
  pages a human; everything else self-heals (FDE.md S4 is this as the customer-ops story).

- **Walk 26 — gateway webhook shape (§9 change #4, the receiver half).** `POST /webhooks/gateway`
  (payment-service): Stripe-scheme signature — `X-Gateway-Signature = hex(HMAC-SHA256(secret,
  "<X-Gateway-Timestamp>.<raw body>"))`, secret `payment.webhook.secret` (env `WEBHOOK_SECRET`,
  local default `whsec_local_demo`), ±300s replay window, constant-time compare
  (`MessageDigest.isEqual`), **verified on the RAW body before any parsing** (bind-then-reserialize
  verifies your formatting, not theirs — the classic broken receiver). Events
  `payment.captured` / `payment.capture_failed` land in `PaymentService.applyGatewayEvent`:
  AUTHORIZED moves, replays absorb idempotently, contradictions log `webhook_state_conflict` (a
  reconciliation item, never force-applied), unknown types/refs ACK + log (non-2xx = the gateway
  redelivers forever). **Verified:** payment suite 38/38 green; the shipped verifier run standalone —
  7 asserts + **byte-for-byte openssl parity** (`bccf2f39…` both sides). Postman folder 4 gained a
  signed webhook request (pre-request script computes the HMAC live via CryptoJS). curl twin:

  ```bash
  TS=$(date +%s); BODY='{"type":"payment.captured","gatewayRef":"<from GET /payments/{id}>"}'
  SIG=$(printf '%s' "$TS.$BODY" | openssl dgst -sha256 -hmac whsec_local_demo -r | cut -d' ' -f1)
  curl -i -X POST localhost:8083/webhooks/gateway -H "Content-Type: application/json" \
       -H "X-Gateway-Timestamp: $TS" -H "X-Gateway-Signature: $SIG" -d "$BODY"
  ```

  ~~Still open from §9 #4 (honest): daily reconciliation against the gateway ledger.~~ ✅ walk 27;
  the "no event table" §3-7 flag ✅ walk 34 (below).

- **Walk 75 (2026-11-22) — graceful shutdown ×4 (`server.shutdown: graceful`).** The narration
  worker got a SIGTERM drain in walk 70; the Java twin is one Boot lever per service: stop
  ACCEPTING on SIGTERM, let in-flight requests finish, bounded by
  `spring.lifecycle.timeout-per-shutdown-phase: 20s` (longer than a worst-case saga hop chain,
  shorter than any orchestrator's kill patience). The layering stays honest in each yml comment:
  **crash-safety is the correctness story** (outbox, idempotent consumers, TTL'd locks,
  XACK-after-commit, dangling-saga recovery) — drain just keeps ROUTINE deploys from
  manufacturing the dangling sagas / PEL takeovers / burned attempts that machinery exists to
  repair. HLD H17 (zero-downtime deploy) now anchors on both tracks. **Verified: all 4 ymls
  yaml-parsed (`shutdown=graceful`, timeout=20s each); notification suite 5/5 BUILD SUCCESS.**

- **Walk 55 (2026-11-21) — business metrics + the H14 dashboard shipped.** Walk 49 gave the
  free JVM/HTTP metrics; this adds the numbers those can't see: **`ticketing_outbox_unpublished`**
  (booking `OutboxMetrics` — a scrape-time COUNT on the drained-by-design table; DB down ⇒ NaN
  gap, which IS the signal) and **`ticketing_stream_length` / `ticketing_stream_dlq_length`**
  (notification `StreamMetrics` — scrape-time XLEN; Redis down ⇒ **-1, not 0 and not a gap** —
  on an optional intake, "unreadable" must stay visibly distinct from "empty"). All four ymls
  now publish latency histogram buckets (`percentiles-histogram."[http.server.requests]"` —
  bracket notation, it's a map key) so Prometheus can compute real p99. And
  **`grafana/ticketing-dashboard.json`** — import-ready (datasource templated): RED with the
  refusals-vs-failures split (guard 429/503 graphed as "the system working", 5xx-minus-503 as
  failures), p99 panels, and the async gauges with the red threshold AT DLQ=1 ("the one that
  pages" is now a line on a chart, not a sentence in a doc). **Verified: booking subset 16/16 +
  notification 5/5 BUILD SUCCESS, payment+inventory test-compile clean, all 4 ymls
  yaml-parsed with the key landing under `management.metrics`, dashboard JSON validated.
  A live scrape still needs a booted stack (§7) — the curl one-liner from walk 49 applies.**

- **Walk 49 (2026-11-15) — `/actuator/prometheus` on all four services (micrometer).** Narration
  got a hand-rolled `/metrics` in walk 47; the Java track takes the opposite, equally-defensible
  rung: `micrometer-registry-prometheus` (runtime scope) + `prometheus` added to the management
  exposure — Boot's auto-config now serves JVM, HTTP-server, datasource-pool and scheduler metrics
  in Prometheus exposition with ZERO app code. The pairing IS the interview beat (LLD catalog's
  new **Facade** row): hand-rolled when you own six metrics (§3-7), the facade when you want the
  ecosystem's free instrumentation and accept a dependency + its metric names. Exposure stays
  `health,info,prometheus` only (env/beans/heapdump remain closed — the inventory yml's old
  security comment still governs); prod puts the scrape surface behind the network boundary.
  **Verified: payment 41/41 + notification 5/5 + booking subset 16/16 + inventory test-compile,
  all BUILD SUCCESS with the new dependency. A live scrape needs a booted service + DB (§7) —
  honestly not run; `curl :8082/actuator/prometheus` is the one-liner when the stack is up.**

- **Walk 48 (2026-11-15) — `RUNBOOK.md`: the ticketing on-call one-pager.** Narration's runbook
  finally has its track-C twin: a first-5-minutes triage (health ×4, saga-status-tells-the-hop,
  correlation-grep-first) + a 10-row symptom→check→action table where every check is a shipped
  endpoint/log/redis-cli command (stuck sagas self-heal via the leased sweep; **DLQ growth is the
  one thing that pages**; 429-vs-waiting-room decision; shed-cap honesty — find the slow hop
  before raising the cap; reconciliation = report-never-auto-fix) + the "what this platform will
  NOT do" ghost-hunting killer (no oversell, no silent money loss, no lost events, no locked door
  on Redis outage) + the escalation packet. Deposited as HLD.md **H14** (golden signals / RED,
  refusals-vs-failures split, symptom-alerts-cause-dashboards).

- **Walk 45 (2026-11-15) — Postman: the new guards made clickable.** Folder 4's webhook now
  carries a fresh `eventId` per send, plus a new request pinning `eventId=evt_demo_fixed_001` —
  send it twice and watch `duplicate_event` come back from the walk-34 ledger with the state
  machine never consulted (REDELIVERY vs CONTRADICTION, observable). New folder 7 = the walk-43
  waiting-room drill: enter as A/B, watch `admitted` flip at the release tick, then see an
  un-admitted client's booking die at the filter with 429 + Retry-After (test-scripted).
  Collection JSON re-validated.

- **Walk 43 (2026-11-15) — VIRTUAL WAITING ROOM (ROADMAP Phase-4's crown jewel, local-Redis twin).**
  The flash-sale problem the front-door ladder can't finish: shed 503s and the bucket 429s REFUSE
  overload, but on a Coldplay drop 50k *honest* users all deserve in eventually, in arrival order,
  without hammering the saga path. The waiting room turns the herd into **a counter in Redis**:
  `POST /waiting-room/enter` → one atomic Lua call (`redis/waiting_room_enter.lua`) assigns ONE
  queue number per client (idempotent — polling never re-queues you), judges it against `wr:head`,
  and on admission mints a TTL'd pass (`wr:pass:<client>`, 5 min to book). A **leased releaser
  tick** (walk-16's `SweepLease` reused — N replicas, one admit per tick, else the advertised rate
  silently multiplies) bumps head by `admit-per-tick`: **controlled release — the backend ingests
  at ITS pace, not the crowd's**; head is clamped to tail (an inflated head would hand the next
  entrant a queue-skipping free pass). `WaitingRoomFilter` (@Order 4) completes the ladder:
  correlation(1) → shed(2, process survival) → bucket(3, the scalper's loop) → waiting room(4,
  sequencing the honest crowd). **OFF by default** (`booking.waitingroom.enabled=false` — outside
  a sale it's one boolean check); **fail-OPEN** on Redis errors (a cache outage must not lock the
  door — shed+bucket are the backstops). A waiting user costs O(1) Redis ops and zero DB work.
  AWS twin (Phase 4 proper) = same design over SQS + API-GW usage plans + DynamoDB-TTL — backend
  swap, not redesign. **Verified: `test-compile` clean + Docker-free subset 16/16 BUILD SUCCESS;
  the Redis live drill is scripted in REDIS_LAB drill §7 but NOT run this walk — Docker daemon was
  down (honest flag; run it next time the container is up).**

- **Walk 34 — webhook event ledger: redelivery vs contradiction, disambiguated.** Walk 26 deduped
  "honestly by the state machine" — but the state machine cannot tell a REDELIVERY from a
  CONTRADICTION: a replayed `capture_failed` landing after the capture read as
  `webhook_state_conflict` (a human-chased reconciliation item) when it was just the gateway
  re-sending. New `webhook_events` table (**V4 migration**, event_id PK) + optional `eventId` in the
  payload (Stripe's `evt_…` shape): a **seen event id acks as `duplicate_event` without touching the
  state machine at all**. Design beats: the ledger is recorded **best-effort AFTER the state tx
  commits** — the state machine REMAINS the correctness story (a crash in the window just means the
  redelivery takes the old idempotent path); a concurrent duplicate's insert loses on the PK and is
  swallowed as bookkeeping; and **`unknown_ref` is deliberately never recorded** — it's the one
  TRANSIENT outcome (the webhook racing our own auth commit), and recording it would make the
  redelivery that should succeed read as a duplicate forever. `eventId` absent = walk-26 behavior
  unchanged. **Verified: payment suite 38 → 41/41, BUILD SUCCESS** (3 new tests pin: duplicate
  fast-path never consults payments; fresh event applies-then-records; unknown_ref stays
  unrecorded).

- **Walk 27 — gateway-ledger reconciliation (§9 #4 CLOSED end-to-end).** `ReconciliationService`
  (payment-service): our books vs the gateway's ledger — daily sweep (leased, 5-min
  `scheduler_locks` lease, interval `RECONCILIATION_INTERVAL_MS`) + on-demand
  **`GET /payments/reconciliation`** for the local drill. Gateway truth = `GatewayLedger` port
  (auditing ≠ moving money — separate interface) fed by `LedgerRecordingGateway`, a **Decorator**
  the factory wraps around all three adapters (zero adapter changes; records successes only — a
  thrown capture never happened money-wise). Three discrepancy classes: `MISSING_AT_GATEWAY` (we
  captured, gateway disagrees — tickets given for money never taken), `UNRECORDED_LOCALLY` (gateway
  captured, our books don't — the missed-webhook/crash gap this job exists for),
  `ORPHAN_AT_GATEWAY`. **Report, never auto-fix** — diverged money ledgers are a human's call.
  Drill: authorize + capture a payment, hit the endpoint → clean report; then flip a payment's
  state by hand (or kill the service between gateway-capture and commit) → the discrepancy appears,
  each one logged as `reconciliation_discrepancy`. Honest limits: the in-memory ledger resets on
  restart + sees one replica (a real gateway's transactions API is durable/global — the comparison
  logic is what transfers). **Verified:** payment suite 38/38; the shipped decorator + classifier
  run standalone — failed capture NOT recorded, exactly the 3 discrepancy shapes flagged, clean
  pairs silent.

- **Walk 21 — availability cache-aside + stampede defense (shipped).** `AvailabilityCache`
  (inventory): `GET /shows/{id}/seats/availability` now reads `avail:<showId>` first (TTL 3s + ≤500ms
  jitter, `inventory.cache.availability-ttl-ms`) — the UI's 5s poll × N viewers costs the DB
  **~1 query/show/3s**. Stampede = single-flight: a `SETNX avail:fill:<showId>` (own 2s TTL = lease)
  elects ONE rebuilder; losers wait ≤3×50ms for its fill, then fall through to the DB (bounded — never
  a convoy). Invalidation = **DELETE after COMMIT** from every seat-state mutation
  (hold/confirm/release/reconciliation free; update-in-place races an older read, delete-before-commit
  lets a reader cache pre-commit rows). Degrade-not-fail: any Redis error →
  `availability_cache_degraded` → straight to the DB. The cache can never oversell — truth stays at
  hold/confirm (SETNX + @Version); staleness only turns a click into a clean 409. Honest residue
  (flagged): the classic load-old→delete→SET-stale race, TTL-bounded. SeatService now returns the DTO
  (the cached unit); one controller test adapted. Verified: inventory `test-compile` clean (suite is
  Testcontainers-gated) + fill-lock/TTL mechanics live-drilled on the container (REDIS_LAB drill §5).

## Post-review hardening (2026-11-08, §3-14 walks) — the §9 review's own top fixes, shipped

The Phase-1 Architecture Review (`ROADMAP.md` §9) ranked what breaks first under a flash sale and
what a Staff Engineer changes first — then the same walks shipped the top items instead of leaving a
review as advice:

- **`Payment.markFailed()` money-bug (walk 12).** Guard order fixed (CAPTURED now gets the actionable
  "use the refund path" message — was unreachable dead code) AND a latent hole closed: REFUND_PENDING
  (neither terminal nor CAPTURED) could be silently flipped to FAILED, erasing a captured payment's
  refund obligation — the literal "lost money" the system exists to prevent. Only exit now:
  `markRefunded()`. payment-service 38/38 green.
- **Front door bouncer (walk 14).** `LoadShedFilter` on POST /bookings — Semaphore in-flight cap
  (default 16, `booking.shed.inflight-cap`), microsecond RFC-7807 503 + Retry-After at the filter
  layer, slot finally-released. Write path only: during an incident users should POLL status (GET
  stays open), not re-submit. Kills the review's #1 breaks-first (thread-pool exhaustion on a sync
  saga under spike) — the narration track's H4 lesson, ported.
- **Replica-safe outbox (walk 15).** `claimUnpublished` = `FOR UPDATE SKIP LOCKED` (PESSIMISTIC_WRITE
  + Hibernate `lock.timeout=-2`), poller redesigned around `TransactionTemplate`: claim→publish→stamp
  in one tx per small batch (10, ≤10 batches/tick) — two replicas drain disjoint rows, the DB row
  lock IS the lease, no leader election needed. Also fixed en route: the old self-invoked
  `protected @Transactional` methods were proxy-bypassed (decorative). Failure semantics unchanged
  (un-stamped row retries next tick; at-least-once + consumer dedup still the backstop). Booking
  Docker-free tests 16/16 green.
- **Replica-safe sweeps (walk 16).** Recovery + auth-expiry sweeps now run on ONE replica per tick via
  a hand-rolled ShedLock: a `scheduler_locks` lease table (V2 migration in booking AND payment — copied
  per service deliberately) won by one atomic upsert whose WHERE only matches an expired lease; both
  branches use the DB's `now()`, so replica clock skew is irrelevant. A lease (55s, under the 60s tick)
  and NOT SKIP LOCKED row-claims, because the recovery sweep makes HTTP calls per row — row locks held
  across network I/O are a lock-timeout storm waiting to happen; the outbox keeps row-claims, janitors
  take the lease. Fail-closed on lock-table errors (skip the tick — a redundant janitor self-heals).
  §9's breaks-first #3 (double-firing schedulers) closed end-to-end.
- **Third janitor leased (walk 18).** Inventory's `HoldReconciliationService` gets the same
  `scheduler_locks` lease (V2 migration + per-service `SweepLease` copy, 25s lease under the 30s
  tick) — all three sweeps (recovery, auth-expiry, hold-reconciliation) are now one-replica-per-tick.
  Latent find en route (same class as walk 15's): `reconcileExpiredHolds()` → `reconcileOnce()` is
  SELF-invocation, so `@Transactional` never engaged on the scheduled path (each save ran in its own
  implicit tx — harmless here since per-seat frees are independent, but the annotation lied);
  documented at the call site rather than restructuring a janitor into two beans. Verified by
  compile (`test-compile` clean); the inventory suite is Testcontainers/Docker-gated on this
  machine — honestly not run, `@SpringBootTest` wiring means the new bean injects itself.
- **`failure_reason` persisted (walk 17).** The Week-3 flag finally cleared: `markFailed(reason)` now
  WRITES the reason (`V3__payment_failure_reason.sql`, nullable VARCHAR(256), clamped in the entity so
  a chatty gateway decline can't turn a legal transition into a DB error) and `PaymentResponse` exposes
  it — "WHY did payment 4711 fail?" is now a DB query, not a hunt through rotated logs. Old FAILED rows
  stay honestly null (we never knew). payment 38/38 + booking subset 16/16 green after both walks.

## Post-Week-3 hardening (2026-09-20) — Flyway across all 4 services

Bugs 7 (Hibernate silent skip of NOT-NULL column without DEFAULT on
populated table) and 8 (Postgres init script doesn't retro-run against
existing volume) both traced to the same root: **`ddl-auto: update` is
a bootstrap shortcut, not a schema management tool.** Fixed by putting
every service on Flyway:

- `flyway-core` + `flyway-database-postgresql` added to `pom.xml` in
  all four services (Spring Boot 3 needs the DB-specific dep as a
  separate module).
- `src/main/resources/db/migration/V1__initial_<service>_schema.sql`
  in each service — the current entity shape as explicit `CREATE
  TABLE`, including all check constraints and unique indexes.
- `spring.jpa.hibernate.ddl-auto: update` → `validate`. Hibernate now
  only checks the entity ↔ schema shape at startup; it never modifies
  the DB itself.
- `spring.flyway.baseline-on-migrate: true` + `baseline-version: 0`
  — existing (pre-Flyway) populated volumes get baselined and V1
  skipped as "already applied." Fresh volumes run V1 normally. Both
  paths converge on the same schema without a `compose down -v`.
- Bug 7 and Bug 8 are now structurally impossible on any of the four
  services. Adding a column = `V<N+1>__add_<col>.sql`, restart. No
  more manual `ALTER TABLE` in `docker exec psql`.

**Rule locked in:** never edit a shipped V1; new migration goes in
`V<N+1>__<snake_desc>.sql`. Standing rule §3-10 in `AGENTS.md`. Every
service compile-checked clean after the change.

Reason for landing this now, not at Week 4: Week 4 is AWS RDS, which
has no `ddl-auto` option at all. Flyway was going to be required
anyway; better to land it under a working local stack than to debug
schema drift on RDS from cold.

## Week 3 — `payment-service` + outbox + saga rollback + recovery + notification consumer

Week 3 introduces the third microservice (`payment-service`), a fourth
(`notification-service`) as a downstream consumer, and four new patterns
in `booking-service`: outbox for reliable event publishing, refund path
for captured-but-confirm-failed bookings, a dangling-saga recovery
sweep, and correlation-id-across-`@Scheduled`-boundary. **DONE
2026-09-20** through Day 7 (consumer dedup by `event_id`). Junits
deferred per user directive.

**payment-service (`payment-service/` — new module, port 8083):**

- `Payment` entity with 6-state machine (`INITIATED → AUTHORIZED →
  CAPTURED / FAILED / REFUND_PENDING → REFUNDED`), named transition
  methods, `@Version`. Own Postgres DB (`payment`) via
  `db-init/create-payment-db.sh` on the shared server.
- **Adapter + Factory + Strategy** — `PaymentGateway` interface with
  three stubs (`UPIAdapter`, `CardAdapter`, `NetBankingAdapter`).
  `PaymentGatewayFactory` indexes them by `PaymentMethod` enum. Adding
  a fourth method = new adapter + enum value + factory picks it up via
  Spring DI.
- **Two-step auth + capture** — makes the compensating path cleaner
  than Week 2's collapsed `charge()`. Only the `captured-but-confirm-
  fails` branch actually needs a refund.
- Endpoints: `POST /payments` (idempotent on `paymentSessionKey`),
  `/capture`, `/void`, `/refund`, `GET /payments/{id}`.
- `AuthExpirySweepService` — `@Scheduled` void-sweep for expired
  authorizations, self-healing without ops.
- Same cross-cutting as the other services: RFC 7807 `ProblemDetail`,
  `CorrelationIdFilter`, typed `PaymentProperties`.

**booking-service Week 3 changes:**

- **PaymentStub removed** — replaced by real `PaymentClient` (Spring
  `RestClient` + `@Retry` + `@CircuitBreaker`, all Week 2 bug 5+6
  lessons applied from day one: whitelist-only exception config, base-
  type fallbacks). Separate Resilience4j instances for `inventory` and
  `payment` — one being unhealthy doesn't open the other's circuit.
- **Outbox pattern** — `OutboxEvent` entity + `OutboxRepository` +
  `OutboxService` (write event atomic with state change) +
  `OutboxPublisher` (`@Scheduled` drain to `EventBus` stub, which logs
  for now; Phase 3 swaps for SNS with zero code change on the outbox
  side). `BookingConfirmed` fires on happy path.
- **Refund path** — when `/confirm` fails after payment capture, saga
  attempts `paymentClient.refund(...)`. Success → `FAILED`; failure →
  `FAILED_REFUND_PENDING` flag for ops queue.
- **`BookingRecoveryService`** — `@Scheduled` sweep with a 2-minute
  age filter that never races an in-flight saga. Handles PENDING (mark
  FAILED, no side-effects were fired), SEATS_HELD (release + FAILED),
  PAYMENT_INITIATED (query payment-service by paymentId; drive forward
  from AUTHORIZED/CAPTURED, roll back cleanly from FAILED). Every
  driven step relies on downstream idempotency (release, confirm,
  capture, refund all idempotent).
- **Booking entity** gains `payment_id` (Long) and `refund_pending`
  (boolean) columns; `markPaymentInitiated` signature changed to
  `(paymentId, paymentRef)`; `markFailedRefundPending()` added.

**docker-compose.yml** — payment-service added on port 8083; booking-
service `depends_on: payment-service: condition: service_started` (same
rule as inventory: startup coupling defeats runtime resilience).

**Design paper:** `ticketing-platform/WEEK3_DESIGN.md` (~24KB, same
structure as WEEK2_DESIGN.md: state machine, adapters, outbox pattern
mechanics, saga rollback failure matrix, dangling-recovery sweep,
sequence diagrams, 7 more interview Qs pending).

**Week 3 LIVE-VERIFIED 2026-09-20** against a real 3-service stack:
- Full booking saga through inventory + payment (2-step auth + capture)
  → CONFIRMED end-to-end, ₹1000 INR captured via UPI adapter
- **Outbox event verified fired** — `BookingConfirmed` written atomic
  with state change, poller drained it, EventBus logged
  `event_published`, DB shows `published=t` on the outbox row
- Idempotent retry — same key + same body → 200 same booking; different
  body → 422
- **Oversell prevention holds through 3 services** — 2 parallel
  bookings on seat 6 → 1 CONFIRMED + 1 clean 502 (`inventory hold
  returned HTTP 409`), seat exactly BOOKED
- Bug 5's rule verified across the payment path too: a 409 is
  non-transient, retry does not fire, saga fails fast
- Correlation-ID propagated across all three services (single greppable
  trace per booking through booking + payment logs)

**Bug 7 caught live during the verify:** Hibernate's `ddl-auto: update`
silently skipped adding the `refund_pending` NOT NULL column because it
had no DEFAULT clause. Postgres would reject the ALTER, and Hibernate
swallows the DDL rather than failing startup. First booking after
startup crashed with `column b1_0.refund_pending does not exist`. Fix:
add `columnDefinition = "BOOLEAN DEFAULT FALSE"` to the `@Column`
annotation so Hibernate emits a valid ALTER. Live fix during verify:
manual `ALTER TABLE ...` via `docker exec psql`. Prod-safe answer:
Flyway migrations, which write explicit `DEFAULT` clauses.

**Week 3 JUnit clean-pass (2026-09-30).** The end-of-week test pass
deferred per the learning-first rule (implement + live-verify first, write
proper tests over the finished shape). 58 new tests across the three Week 3
services, all green:
- `payment-service` — 37 (state machine, Adapter/Factory/Strategy, the
  authorize→capture/void/refund lifecycle, idempotency, gateway-failure
  translation).
- `notification-service` — 5 (idempotent-consumer dedup: fast
  `findByEventId` skip + slow unique-constraint race catch, plus
  malformed-payload degrade).
- `booking-service` Week 3 additions — 16 (outbox row, atomic-write +
  correlation snapshot, the at-least-once publisher with correlation-id
  restore across the scheduled boundary, and the dangling-saga recovery
  decision tree).

Deliberate choice: these are **pure JUnit/Mockito, no Testcontainers**,
unlike Weeks 1–2. Docker is fragile on this machine, and every invariant
worth pinning here lives in application logic, not DB semantics — a mocked
`PlatformTransactionManager` runs the `TransactionTemplate` callback so the
full flow is exercised DB-less. DB-constraint behaviour stays covered by the
Week 3 Day-4 live evidence above. Ticketing test count is now 124 (inventory
40 + booking 42 + payment 37 + notification 5). One minor find, flagged not
fixed: `Payment.markFailed()`'s "use refund path" branch for CAPTURED is
unreachable (CAPTURED is terminal, so the `isTerminal()` guard throws first).

## Week 2 — `booking-service` (in progress)

Week 2 introduces the second service on this track: `booking-service`, the
saga orchestrator. Full daily plan lives in `ROADMAP.md` §6; day-by-day
state so far:

- **Day 1 — Design (no code).** `WEEK2_DESIGN.md`: booking state machine
  (6 states, invalid transitions blocked at 3 layers), service
  boundaries (booking never touches `seats` directly), orchestration-vs-
  choreography decision with the trigger to revisit pre-committed,
  compensating actions named for every forward step (including the hard
  "payment OK but confirm fails" refund case), idempotency-key end-to-
  end, `POST /bookings` + `GET /bookings/{id}` API contract, 3 sequence
  diagrams (happy, rollback, idempotent retry), and 7 interview
  questions for the Weekend review.
- **Day 3 — Saga wiring, in-process happy + rollback paths.** New:
  `InventoryClient` (Spring `RestClient`, wraps `/hold` + `/confirm` +
  `/release`, forwards `X-Correlation-Id` on every outgoing call),
  `PaymentStub` (always-success unless `booking.payment.simulate-failure`
  is set), `BookingSagaService` (state machine driver:
  `PENDING → SEATS_HELD → PAYMENT_INITIATED → CONFIRMED` on success;
  compensating `/release` + `FAILED` on any downstream failure). State
  transitions on `Booking` are named methods that validate the current
  state — a raw `setStatus()` is unreachable, matching the three-layer
  enforcement in `WEEK2_DESIGN.md §1`. `SagaFailedException` → 502 Bad
  Gateway with `bookingId` in the ProblemDetail. **Every state transition
  runs in its own `TransactionTemplate` (`PROPAGATION_REQUIRES_NEW`)**
  rather than `@Transactional` on same-bean methods (silent proxy bypass
  is the exact class of foot-gun Day 2's bug #3 caught) — the whole saga
  is a sequence of small independently-committed steps, which is exactly
  what a saga is supposed to be. 26 tests total (5 new
  `BookingSagaServiceTest` cases: happy path, hold-conflict on 1st seat
  vs 2nd seat, payment-fail rollback, release-during-compensation-itself-
  fails). Inventory + payment mocked; DB is real Postgres via
  Testcontainers. **Deferred to a follow-up pass:** Resilience4j on the
  outgoing calls (timeout/retry/circuit breaker); real cross-service
  HTTP is Day 4's docker-compose integration.

- **Day 2 — Skeleton + persistence + idempotency.** New Maven module
  `booking-service/` (Spring Boot 3.4.3, Java 17, own Postgres database
  on the same server as inventory's). `Booking` + `BookingSeat`
  entities, `BookingStatus` enum, `@Version`, unique index on
  `idempotency_key`. Reused `GlobalExceptionHandler` (RFC 7807) and
  `CorrelationIdFilter` — **deliberately copied, not extracted into a
  shared library** (shared libs across services couple deploy cycles
  for a class of change that should stay independent). 21 tests, all
  against real Postgres via Testcontainers. Every booking created on
  Day 2 stops at `PENDING` on purpose — the saga arrives Day 3.
  **Three real bugs caught live** during Day 2, all documented in
  `SAGA_LAB.html` §Bug museum: (1) `@Override` on
  `handleMissingRequestHeader` broke against Spring 6.2.x's shifted
  signature — fixed by using a top-level `@ExceptionHandler` instead;
  (2) `@MockBean` import path typo (`.mock.mockito.`, not
  `.mockito.`); (3) **the day-2 bug** — the concurrent-insert race
  test failed with a confusing `AssertionFailure: null id` because
  Hibernate poisons the session the moment a constraint violation
  lands, so catching `DataIntegrityViolationException` in the same
  transaction and continuing (re-read the winning row) is a runtime
  error. Fixed by running the insert in `PROPAGATION_REQUIRES_NEW` via
  `TransactionTemplate`, so the failed insert's transaction rolls back
  in isolation and the outer flow re-reads on a healthy session.

Companion notes artifact for this week: **Saga Lab** at
`ticketing-platform/SAGA_LAB.html` — deep concepts + build log + bug
museum + file-by-file revision, same design system as `SEAT_LOCK.html`.

**Day 4 live-verified (2026-09-18).** Real docker-compose stack up
(postgres + redis + both services via `./mvnw spring-boot:run`).
Six failure experiments run against it, all outcomes match the paper
design in `WEEK2_DESIGN.md`. In the process, **three real bugs caught
live and fixed in-session** (documented in `SAGA_LAB.html` Bug Museum
§B4–B6): (4) Postgres init script silently skipped on a non-fresh
volume — manual DB create was the workaround, prod would need Flyway;
(5) `ignore-exceptions: [InventoryClientException]` matched the retry
subclass `InventoryTransientException` too (Resilience4j uses
`isInstance` matching) — ignore silently beat retry, so retry never
fired despite passing every unit test. Fix: drop `ignore-exceptions`
entirely, whitelist alone suffices. (6) CircuitBreaker fallback threw
`InventoryTransientException` — but Retry's outer aspect matched that
as retryable, so CB-open fast-fail was defeated by 3× wasted retry
rounds per request. Fix: fallback throws the non-transient base
`InventoryClientException`. Both fixes verified live: retry now fires 3×
in ~1500ms; CB opens after threshold and fast-fails in ~200ms
consistent; recovery via half-open probe worked when inventory came
back. All six experiments and all three bug-fix cycles in the
`SAGA_LAB.html` §"Day 4 · LIVE EVIDENCE" card with copy-pasted terminal
output.

## Week 1 Definition of Done

- [x] `hold` / `release` / `availability` endpoints working
- [x] Concurrent same-seat hold → one 200, one clean 409 (no crash, no oversell) — proven twice: automated (`ConcurrentHoldFailureExperimentTest`) and live (two real parallel curls, Day 5 above)
- [x] Redis TTL hold expires correctly (seat free) — `HoldReconciliationService`, Day 3
- [x] Global exception handling + correlation ID in logs — Day 3 / Day 4
- [x] Config env-driven, `.env.example` present, nothing hardcoded — `InventoryProperties`, Day 4
- [x] Docker Compose up → sab chalta hai ek command se — Day 4
- [x] 1+ integration test (Testcontainers) covering concurrent-hold — 2, Day 5
- [x] README with architecture note + run steps + the failure experiment
- [x] pushed to the repo (`GenAiBackend/ticketing-platform/inventory-service/`)

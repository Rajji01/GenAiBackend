# District Ticketing Platform — Architect Roadmap

> **Kya hai ye:** BookMyShow/District-style event ticketing system ko ek microservice se lekar
> FANG-level HLD + production-ready AWS tak le jaane ka complete roadmap.
> **Kiske liye:** Java backend engineer (~6.5 yrs) → Solutions Architect prep.
> **Goal:** Java + Spring Boot + Microservices + AWS + LLD + HLD + Production Engineering — theory nahi,
> ek real distributed system *design, implement, deploy, secure, monitor aur debug* karke.

---

## Status

| | |
|---|---|
| **Week 1** | ✅ DONE — `inventory-service` prod-grade (local) |
| **Week 2** | ✅ DONE — `booking-service` saga orchestrator (sync), cross-service idempotency |
| **Week 3** | ✅ DONE — `payment-service` + outbox + refund + dangling-recovery + `notification-service` + Flyway hardening (last commit `9f3a493`) |
| **Current** | Week 4 (AWS foundation) STARTED — Day 1 design (`WEEK4_DESIGN.md`) + Day 2 Terraform skeleton (`infra/terraform/`, unapplied/unvalidated) done. Week 3 JUnit clean-pass ✅ pushed (`3344957`, 58 tests). Next: Rajat runs `terraform init/validate/plan` + reviews §7 leans, then apply |
| **Domain** | Event ticketing (District / BookMyShow clone) |
| **Soul of the system** | Flash-sale mein bhi *correct* booking — no oversell, no crash, no lost money |

**Week 1 recap (already built):** ek Spring Boot `inventory-service` — Postgres (durable source of truth)
+ Redis (ephemeral TTL holds), two-tier concurrency defense (Redis `SETNX` + Postgres `@Version`),
saga-style compensating actions, self-healing reconciliation sweep, 41 tests on real containers
(Testcontainers, no fakes). Core problem solved: **oversell prevention**.

---

## Table of Contents

1. [Target end-state architecture](#1-target-end-state-architecture)
2. [The Path — macro progression](#2-the-path--macro-progression)
3. [Phase-by-phase detail](#3-phase-by-phase-detail)
4. [Weekly arc](#4-weekly-arc)
5. [Daily rhythm template](#5-daily-rhythm-template)
6. [Week 2 — detailed daily plan](#6-week-2--detailed-daily-plan)
7. [The 8-question AWS framework](#7-the-8-question-aws-framework)
8. [How to use this file](#8-how-to-use-this-file)

---

## 1. Target end-state architecture

Ye final system hai jise build karna hai. Har box ek **genuine business capability** hai —
"service exist karti hai isliye" nahi.

```
                          ┌─────────────┐
              Client ────►│  CloudFront │  (catalog static + CDN)
                          └──────┬──────┘
                                 ▼
                          ┌─────────────┐    ┌──────────┐
                          │ API Gateway │◄───│  Cognito │ (auth / JWT)
                          │   + WAF     │    └──────────┘
                          └──────┬──────┘
                                 ▼  (ALB → ECS Fargate)
        ┌────────────┬───────────┼────────────┬──────────────┐
        ▼            ▼           ▼            ▼              ▼
  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────────┐
  │ catalog  │ │inventory │ │ booking  │ │ payment  │ │ notification │
  │ (read-   │ │(seats/   │ │(SAGA     │ │(gateway +│ │ (fan-out     │
  │  heavy)  │ │ holds) ✅│ │ orch.)   │ │ webhook) │ │  consumer)   │
  └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘ └──────┬───────┘
       │            │            │            │              │
    Aurora      RDS + Redis   RDS + Outbox  RDS/Dynamo    (consumes)
    + Redis     (ElastiCache)    │
                                 ▼
                     ┌────────────────────────┐
                     │ EventBridge / SNS→SQS  │  ◄── event backbone
                     └───────────┬────────────┘
                                 ▼
                     ┌────────────────────────┐
                     │ analytics (Kinesis→S3  │
                     │ → Athena) + Lambda     │
                     └────────────────────────┘

  Cross-cutting: CloudWatch + X-Ray tracing, Secrets Manager, KMS,
  Terraform (IaC), GitHub Actions → ECR → ECS (CI/CD), DLQs everywhere.
```

**Services (7):** catalog, inventory (✅ done), booking, payment, notification, analytics,
+ identity (mostly Cognito). Sab progressively add honge — jab genuine zaroorat aayegi.

**Why this domain:** Ticketing ka *the* HLD problem hai the **flash sale** — 50,000 log ek Coldplay/Diljit
show pe ek saath toot padte hain. Tab bhi:
(a) koi seat double-book na ho, (b) system crash na ho, (c) paisa kate to ticket mile / na mile to refund ho,
(d) har user ko clean response mile. Pura roadmap isi ek problem ke around bana hai.

---

## 2. The Path — macro progression

| Phase | Weeks | Ek-line goal | New services | Core HLD problem | New AWS |
|-------|-------|--------------|--------------|------------------|---------|
| **1. Distributed Core** | 2–3 | 2 services baat karein, booking saga bane | booking, payment | Saga orchestration, cross-service idempotency, outbox | — (local) |
| **2. First AWS Landing** | 4–5 | System real AWS pe chale, sync→async | — | Managed infra, async decoupling | IAM, VPC, RDS, ECR, ECS Fargate, ALB, Secrets Mgr, SQS, SNS, DLQ |
| **3. Event-driven maturity** | 6–7 | Fan-out events + read-heavy catalog | catalog, notification | Pub/sub fan-out, CQRS-lite, caching, eventual consistency | EventBridge, ElastiCache, CloudFront, Aurora |
| **4. Scale & Flash-Sale** | 8–9 | 50k concurrent users survive | — | Virtual waiting room, load-leveling, rate limit, NoSQL-at-scale | DynamoDB, autoscaling, API GW throttling |
| **5. Security hardening** | 10 | Kaun kya access kar sakta — verify | identity | AuthN/AuthZ, bot/scalper defense, least privilege | Cognito, WAF, KMS, IAM roles |
| **6. Observability** | 11 | "Booking slow kyun hua" 2 min mein pata chale | — | Distributed tracing, correlation, alerting | CloudWatch, X-Ray/ADOT, alarms |
| **7. CI/CD + IaC** | 12 | Ek push → prod, ek command → poora env | — | Reproducibility, safe deploys, rollback | Terraform, CodePipeline/GH Actions, blue-green |
| **8. Serverless + Analytics** | 13 | Sahi jagah Lambda, event analytics pipeline | analytics | When serverless wins, stream processing | Lambda, Kinesis, S3, Athena |
| **9. Production Hardening** | 14 | Kuch bhi toote to system zinda rahe | — | Chaos, DR, multi-AZ, cost | Multi-AZ, backups, cost tools |
| **10. GenAI Layer** | 15+ | System ke upar AI (long-term goal) | ai-service | Semantic search, RAG support agent | Bedrock / OpenSearch (+ Claude/LangChain stack) |

**Golden rule:** har naya AWS service introduce hote waqt 8 questions cover karo (see [section 7](#7-the-8-question-aws-framework)).

---

## 3. Phase-by-phase detail

### Phase 1 — Distributed Core (Weeks 2–3) — *sabse important HLD phase*

Ek service se multi-service architecture. Yahi woh moment hai jahan asli distributed complexity shuru hoti hai —
architect interviews ke ~60% questions isi phase se.

- **Naye services:** `booking-service` (saga orchestrator — system ka dimaag), `payment-service` (abhi stub gateway).
- **HLD problems:**
  - **Saga pattern** — booking = hold seat (inventory) + charge (payment) + confirm = distributed transaction.
    2PC kyun nahi (blocking, coordinator SPOF). Orchestration (booking coordinate kare) vs choreography
    (services aapas mein events se). Hum **orchestration** chunenge — kyun likh ke rakhna.
  - **Compensating transactions** — payment fail → seat release. (Week 1 mein chhoti scale pe kiya tha; ab
    service-boundary ke paar.)
  - **Idempotency across services** — client `Idempotency-Key` bhejega; network retry pe double booking na ho.
  - **Outbox pattern** — booking + event dono ek DB transaction mein likho, poller publish kare. Dual-write
    problem solve. (Week 1 mein deliberately nahi tha — ab neenv.)
  - **Dangling saga recovery** — booking crash jab seat HELD tha but CONFIRMED nahi. Kaun clean karega?
    (Reconciliation ka distributed version.)
- **LLD:** booking **state machine** (State pattern vs enum+switch — kab worth), **Command pattern** for saga
  steps (execute/compensate), **Strategy** for payment methods (UPI/Card/NetBanking).
- **AWS:** abhi zero (deliberate). Pehle distributed problem local (docker-compose) pe feel karo, phir AWS —
  warna AWS-debugging + distributed-logic-debugging ek saath = chaos.
- **Analogy:** Zomato order — restaurant accept (inventory) → payment → delivery assign (confirm). Koi step
  fail → gracefully rollback/retry. Saga exactly yahi.

### Phase 2 — First AWS Landing (Weeks 4–5)

2–3 service ka system real AWS pe, aur sync coupling ko async mein todo.

- **Week 4 — infra foundation:** IAM (roles, least privilege, *no hardcoded creds*), VPC (public/private subnets,
  NAT, security groups), RDS Postgres (Multi-AZ), Secrets Manager (DB creds), ECR, ECS Fargate, ALB.
  Deploy inventory + booking.
- **Week 5 — async decoupling:** SQS, SNS, DLQ, visibility timeout, redrive. booking→notification ko async.
  Outbox rows ab SQS mein.
- **Key decision to justify:** ECS Fargate vs EC2 vs Lambda — inventory/booking ke liye Fargate kyun.

### Phase 3 — Event-driven maturity (Weeks 6–7)

- **notification-service** — SNS→SQS fan-out (`BookingConfirmed` → email + SMS + push parallel).
  **EventBridge** for routing + schema registry.
- **catalog-service** — read-heavy (10,000 reads : 1 write). **ElastiCache caching**, **CloudFront CDN**,
  **Aurora read replicas**, **eventual consistency** (catalog ka "seats available" count eventually consistent;
  real truth inventory ke paas). **CQRS-lite** intro.
- **Analogy:** BookMyShow home page (catalog) crash nahi hona chahiye chahe booking busy ho — read/write
  alag scale.

### Phase 4 — Scale & Flash-Sale (Weeks 8–9) — *the crown jewel*

System ko "toy" se "real ticketing" banata hai. Coldplay/Diljit ticket-drop scenario.

- **Virtual waiting room** — 50k log ek saath → sab andar mat aane do; queue + token + controlled release.
  ✅ **local-Redis twin SHIPPED (§3-14 walk 43, 2026-11-15):** `POST /waiting-room/enter` (atomic Lua,
  one number per client) + leased releaser tick + pass-gated `WaitingRoomFilter` (@Order 4), OFF by
  default, fail-open. AWS version = same design over SQS/usage-plans/DynamoDB — backend swap.
- **Queue-based load leveling** — spike SQS absorb kare, backend apni speed pe process (backpressure).
- **Rate limiting / throttling** — API Gateway usage plans, token bucket.
- **DynamoDB** — idempotency table (TTL auto-cleanup — no reconciliation sweep!) + high-write booking log.
  DynamoDB *kyun* Postgres ke bajaye (predictable single-digit ms at any scale, partition-key design).
- **Autoscaling** — ECS target tracking.

### Phase 5 — Security (Week 10)

Cognito (user auth, JWT), WAF (scalper/bot defense — ticketing ka real problem), KMS (encryption at rest/transit),
fine-grained IAM. "Kaun kya access kar sakta, aur AWS verify kaise karta."

### Phase 6 — Observability (Week 11)

`CorrelationIdFilter` ab distributed. CloudWatch metrics/alarms/composite alarms, **X-Ray ya ADOT
(OpenTelemetry)** distributed tracing — poore saga ka ek trace (booking→inventory→payment).
Scenario: *"Booking API slow, latency kahan?"* → trace se pinpoint.

### Phase 7 — CI/CD + IaC (Week 12)

**Terraform** — poora env ek command se destroy + recreate. GitHub Actions → test → Docker build → ECR →
ECS deploy → health check → blue/green + rollback.

### Phase 8 — Serverless + Analytics (Week 13)

**Lambda** jahan woh actually jeette — hold-expiry (scheduled), payment webhook, image processing.
**Kinesis → S3 → Athena** analytics pipeline. "Serverless kab win karta" ka honest answer.

### Phase 9 — Production Hardening (Week 14)

Failure-first chaos: AZ down, DynamoDB throttle, Redis down, ECS task crash. Har ek ke liye
**Detection → Impact → Recovery → Prevention**. Cost optimization, DR, backups.

### Phase 10 — GenAI Layer (Weeks 15+) — *long-term goal*

System ke upar AI: catalog **semantic search** ("family-friendly comedy near me this weekend"),
**RAG support agent** (booking/refund queries), aur **ArchMaster** iss real system ko case-study bana ke use kare.
Claude/LangChain stack yahan plug.

---

## 4. Weekly arc

| Week | Goal |
|------|------|
| 1 ✅ | inventory-service prod-grade local (DONE) |
| 2 ✅ | booking-service + saga orchestration (sync), cross-service idempotency (DONE) |
| 3 ✅ | payment-service stub + outbox pattern + saga rollback + dangling recovery + notification-service + Flyway hardening (DONE) |
| 4 | AWS foundation (IAM/VPC/RDS/ECR/ECS Fargate/ALB) — 2 services live — **NOT started** |
| 5 | SQS/SNS/DLQ — sync→async decoupling |
| 6 | notification-service + SNS fan-out + EventBridge |
| 7 | catalog-service + ElastiCache + CloudFront + eventual consistency |
| 8 | Flash-sale: virtual waiting room + load-leveling + rate limiting |
| 9 | DynamoDB (idempotency + booking log) + autoscaling |
| 10 | Cognito + WAF + KMS + least-privilege IAM |
| 11 | CloudWatch + X-Ray tracing + alarms |
| 12 | Terraform + CI/CD + blue-green + rollback |
| 13 | Lambda + Kinesis→S3→Athena analytics |
| 14 | Chaos + DR + cost + production hardening |
| 15+ | GenAI: semantic search + RAG agent + ArchMaster tie-in |

---

## 5. Daily rhythm template

Har week isi rhythm pe chalega (realistic scope: 2–3 focused hours/day):

- **Day 1 — Design:** mental model + dry-run trace + LLD/HLD decisions + API contract. **Zero code.**
- **Day 2–3 — Implement:** Spring Boot code + tests.
- **Day 4 — AWS/Integration:** deploy ya wire-up (early weeks local, Phase 2+ real AWS).
- **Day 5 — Failure experiment:** ek cheez jaan-bujh ke todo, dekho, fix karo.
- **Weekend — Review + LLD + Interview:** architecture review, LLD Q&A, interview questions
  (answer pehle, evaluate baad mein), Definition of Done check, notes.

---

## 6. Week 2 — detailed daily plan

**Goal:** `booking-service` khada karo jo saga orchestrator ho — inventory ko call kare (sync REST pehle),
booking state machine chale, idempotency service-boundary ke paar kaam kare.
**Abhi local (docker-compose), koi AWS nahi.**

- **AWS services:** none (deliberate).
- **Domain capability:** "user ek booking initiate karta hai jo seat hold + payment coordinate karti hai."

### Day 1 — Design (no code)
- Booking **state machine**: `PENDING → SEATS_HELD → PAYMENT_INITIATED → CONFIRMED` (+ `FAILED`, `EXPIRED`).
  Har transition ka trigger + invalid transitions block (e.g. `EXPIRED→CONFIRMED`).
- Service boundaries: booking-service = booking aggregate owner; seats = inventory ke. booking sirf inventory ke
  `/hold` + `/confirm` call kare, seat directly touch na kare.
- **Saga: orchestration** decide karo — booking central coordinator. Choreography kyun nahi (abhi) — likho.
- Idempotency-Key: client header → `bookings` table pe unique constraint → dup = same booking return.
- API contract: `POST /bookings` (showId, seatIds, holderId, Idempotency-Key) → 201; `GET /bookings/{id}`.
- **Deliverable:** diagram + state-transition table + API contract. Code nahi.

### Day 2 — Build (skeleton + persistence)
- `booking-service` Spring Boot 3.4 / Java 17, apna Postgres schema (database-per-service).
- `Booking` entity + `BookingStatus` enum + `@Version` + `idempotency_key` unique.
- `BookingController` (`POST`, `GET`) + DTOs + reuse `GlobalExceptionHandler` + `CorrelationIdFilter`.
- Idempotency store: dup key → existing booking return (naya insert nahi).

### Day 3 — Build (saga happy path)
- `InventoryClient` (Spring `RestClient`) → inventory `/hold` + `/confirm`.
- Orchestrator: `PENDING` → hold → `SEATS_HELD` → payment stub success → confirm → `CONFIRMED`.
- **Resilience4j:** timeout + retry + circuit breaker on `InventoryClient`.
- **Correlation ID propagation:** `X-Correlation-Id` booking→inventory forward — ek booking, ek ID, dono logs.

### Day 4 — Local integration
- booking-service ko `docker-compose` mein (inventory + booking + dono Postgres + Redis).
- E2E curl: `POST /bookings` → dono DB verify (inventory seat `BOOKED`, booking `CONFIRMED`).
- Do parallel bookings same seat → ek jeete, ek clean fail (Week 1 guarantee ab service ke through).

### Day 5 — Failure experiments (min 2)
1. **inventory down mid-saga** → booking hang na ho; timeout → `FAILED`; kuch held nahi to compensate nahi.
2. **hold OK but payment fail** → compensating action: inventory `/release` → seat `AVAILABLE`, booking `FAILED`.
   (Saga rollback — Day 5 ka star.)
3. **confirm response lost** → same Idempotency-Key retry → same `CONFIRMED`, no double-book.

### Weekend — Review + LLD + Interview
- **LLD deep-dive:** State pattern vs enum+switch (kab worth?); Command pattern for saga steps
  (execute + compensate) — dry run.
- **Interview questions** (interviewer poochega, tu answer, phir evaluate — answer pehle mat dekho):
  1. Booking flow ke liye orchestration vs choreography saga — kaunsa aur *kyun*?
  2. Seat hold ho gaya but payment fail — exactly kya compensate, aur agar compensation *bhi* fail?
  3. Idempotency-Key kahan store, kab tak valid, uniqueness kis field pe?
  4. booking crash — seat HELD, CONFIRMED nahi. Recovery strategy? (dangling saga)
  5. Sync REST booking→inventory ka core problem? Async kab justify?
  6. 2PC kyun avoid ticketing mein?
  7. `EXPIRED` booking ko `CONFIRMED` hone se kaise roko — kis layer pe?

### Definition of Done
- [ ] booking-service compose mein chalta hai, apna DB
- [ ] `POST /bookings` happy path E2E works
- [ ] Idempotency: dup request = 1 booking
- [ ] Saga rollback: payment fail → seat released
- [ ] Timeout + circuit breaker on inventory client
- [ ] Correlation ID dono services mein flow karti hai
- [ ] Tests (Testcontainers): controller slice + 1 E2E saga test + 1 rollback test

> **Week 3 tab shuru** jab ye DoD tick ho jaye. Progressive complexity — ek week at a time.

---

## 7. The 8-question AWS framework

Har naya AWS service introduce hote waqt ye 8 answer karo (answer khud pehle, mentor evaluate baad mein):

1. **WHY?** — Is application ko iski zaroorat kyun?
2. **WHAT?** — Service kya provide karti hai?
3. **HOW?** — Spring Boot ke saath integrate kaise?
4. **TRADE-OFF?** — Kaun se alternatives the?
5. **FAILURE?** — Fail ho gayi to kya hota hai?
6. **SCALE?** — Load badhne pe kaise behave karti hai?
7. **SECURITY?** — Secure kaise karein?
8. **COST?** — Cost kya drive karta hai?

**Never** koi AWS service sirf isliye add karo ki woh exist karti hai. Requirement → Architecture problem →
Service selection → Implementation → Deployment → Failure test → Optimization → Interview question.

---

## 8. How to use this file

- Ye **living document** hai — har week complete hone pe weekly arc mein ✅ mark karo aur us week ka detailed
  daily plan (Week 2 jaisa) add karte jao.
- Repo mein `ROADMAP.md` ke naam se root pe rakho.
- Har phase ke end pe ek **Architecture Review** section add karo: What's good / What's weak /
  What would break in production / What a Staff Engineer would change.
- Final goal: ye repo aur README itne strong ho ki dekhne wale ko lage tumne AWS architecture *samjhi* hai,
  tutorial follow nahi kiya.

---

## 9. Phase-1 Architecture Review (Weeks 1–3) — the §8-mandated review, written 2026-11-08

> §8 ka rule: "har phase ke end pe ek Architecture Review section add karo." Phase 1 (distributed core)
> Week 3 pe close hua tha; ye uski Staff-Engineer-lens review hai — **What's good / What's weak / What
> breaks in production first / What a Staff Engineer changes first.** Har point asli code pe anchored.

### What's good (keep, and say WHY in interviews)

- **Oversell is structurally impossible, twice.** Redis `SETNX` hold (fast, TTL) + Postgres `@Version`
  (durable truth) — two INDEPENDENT defenses at two layers; the failure experiment proved one winner,
  one clean loser. This is the system's soul, and it held.
- **The saga compensates, and the dual-write is dead.** Orchestrated saga (booking = brain) with real
  compensation (payment fail → seat release), and the **outbox** writes state + event in ONE
  transaction — the poller publishes later. No "DB updated but event lost" window anywhere.
- **Idempotency at three layers.** Client `Idempotency-Key` (unique constraint → same booking back),
  consumer dedup by `event_id` (fast-path + unique-constraint race catch), and idempotent retries on
  every mark-* path. A retry storm costs one booking, not N.
- **Crashes are a planned state.** Dangling-saga recovery (HELD-but-never-CONFIRMED swept), auth-expiry
  sweep, reconciliation — the system assumes it WILL die mid-saga and has a janitor for every mess.
- **State machines own their transitions.** Named `mark*()` methods + guards, DB CHECK constraints,
  Flyway `validate` (never `ddl-auto`). Today's walk proved the value AGAIN: the `markFailed()` guard
  review found REFUND_PENDING could be silently failed — **a captured payment's refund obligation
  erased** — caught and closed in the entity, not in a code-review comment (`Payment.java`, 38 tests).
- **One request, one id, four services.** `CorrelationIdFilter` + MDC across the scheduled boundary.

### What's weak (named honestly)

- **The saga is fully SYNC.** booking → inventory → payment over REST: latencies ADD, availabilities
  MULTIPLY. One slow leg holds a booking thread hostage — the flash-sale shape kills exactly this.
- **Every scheduler assumes ONE instance.** Outbox poller, recovery sweep, auth-expiry sweep — at 2
  replicas they all double-fire. At-least-once + consumer dedup absorbs it today, but it's waste by
  design and a correctness bet on dedup being everywhere forever.
- **booking-service has no front door protection.** No in-flight cap, no per-client rate limit — the
  narration track shipped both (H4, token bucket); ticketing's write path is naked to a spike.
- **Payment gateway is a stub** (UPIAdapter simulation). Real money = webhooks, async confirmation,
  reconciliation against the gateway's ledger — none of that shape exists yet.
- **Smaller debts:** ~~`markFailed(reason)` still drops `reason`~~ ✅ SHIPPED (walk 17): `failure_reason`
  column via `V3__payment_failure_reason.sql`, written by `markFailed` (clamped to column width),
  exposed on `PaymentResponse` — the 3am "WHY did payment 4711 fail?" now has a DB answer, not a
  rotated-away log line. Still open: secrets live in compose env (Secrets Manager is the Week-4 leg);
  Redis-down degrade story on the hold path is untested as an experiment.

### What breaks in production FIRST (ranked, flash-sale lens)

1. **Thread-pool exhaustion on booking under a spike** (sync saga + slow inventory/payment = every
   Tomcat thread parked → the whole service 503s, including GETs). The metastable-overload class.
2. **DB connection pool on inventory** — every hold is a row-lock dance; pool exhausts before CPU.
   **→ READ half ✅ SHIPPED (walk 21): availability cache-aside** — `AvailabilityCache` (3s TTL +
   jitter, single-flight SETNX fill-lock so an expiry under 10k pollers costs the DB ONE SELECT,
   delete-on-COMMIT from hold/confirm/release/reconciliation, degrade-to-DB on any Redis error).
   The UI's 5s poll × N viewers now costs the DB ~1 query/show/3s. The WRITE half (hold row-locks)
   remains the true pool risk — that's change-#1's queue, not a cache's job.
3. **Double-firing schedulers at the first scale-out** — duplicate outbox sends amplify downstream load
   exactly when the system is already hot.
4. **Redis eviction/down during a drop** — holds fail; does the user see a clean "try again" or a 500?
   (Untested — named above.)

### What a Staff Engineer changes FIRST (ordered, each maps to a roadmap week — the roadmap's
sequencing survives this review, which is the best thing you can say about a roadmap)

1. **Queue-based load leveling + async saga legs** — the spike lands in SQS, workers drain at their
   pace (→ **Week 5**, and the narration P4 shape already proves the pattern in this repo).
   **→ locally-testable twin ✅ SHIPPED (walk 20): Redis Streams EventBus** — `EventBus` is now an
   interface; `RedisStreamEventBus` (`booking.outbox.transport=stream`) XADDs outbox events to
   `ticketing.events`, notification's `StreamEventConsumer` reads as consumer group
   `notification-service` (XREADGROUP '>' + own-PEL replay from 0, XACK only after the idempotent
   receive commits, malformed → `ticketing.events.dlq`). The booking→notification hop can now run
   queue-decoupled TODAY on local Redis; Week 5's SQS/SNS becomes a third EventBus impl, callers
   unchanged. Honest flags: no XAUTOCLAIM sweep, no park-after-N — future walks.
2. **Front-door guards on POST /bookings** — bounded in-flight + per-client rate limit, microsecond
   503/429 + Retry-After (→ **Week 8**; the exact H4/token-bucket lesson, already built once here).
   **→ in-flight half ✅ SHIPPED same-day (walk 14): `LoadShedFilter`** — Semaphore cap (default 16,
   `booking.shed.inflight-cap`), write-path only (GETs stay open so users poll instead of re-submit),
   RFC-7807 503 + Retry-After written at the filter layer, slot finally-released.
   **→ per-client half ✅ SHIPPED (Redis walk): `RateLimitFilter` + `RedisRateLimiter`** — distributed
   token bucket as ONE atomic Lua script in Redis (capacity 10 / 2 per sec per client, Redis TIME as
   the single clock, 429 + exact Retry-After, fail-open on Redis errors with the shed as backstop).
   Live-drilled on the local container; see `REDIS_LAB.html`. Front-door guards COMPLETE: both §9
   change-#2 halves now exist.
3. **Make schedulers replica-safe** — `FOR UPDATE SKIP LOCKED` on outbox/sweep queries (or leader
   election) BEFORE the first scale-out, not after the first double-fire incident.
   **→ outbox half ✅ SHIPPED same-day (walk 15):** `claimUnpublished` (PESSIMISTIC_WRITE +
   `lock.timeout=-2` = Postgres SKIP LOCKED) + the poller redesigned around `TransactionTemplate` —
   claim→publish→stamp in ONE tx per small batch (10, max 10 batches/tick), so two replicas drain
   DISJOINT rows with zero coordination. Bonus latent fix: the old `protected @Transactional`
   self-invoked methods were proxy-bypassed (decorative annotations) — now explicit.
   **→ sweep half ✅ SHIPPED (walk 16):** recovery + auth-expiry sweeps now gate each tick on a
   hand-rolled ShedLock — a `scheduler_locks` lease table (V2 in booking AND payment) won by ONE
   atomic upsert (`ON CONFLICT … DO UPDATE … WHERE locked_until <= now()`, DB clock both sides, so
   replica clock skew is irrelevant). Deliberately a LEASE, not SKIP LOCKED row-claims: the recovery
   sweep makes HTTP calls per row, and holding row locks across network I/O invites lock-timeout
   storms — the outbox (in-process publish) keeps row-claims, the janitors take a per-tick lease.
   Fail-closed: lock table unreachable → skip the tick (a redundant janitor self-heals next minute).
   Idempotency remains the correctness story; the lease only suppresses duplicate work.
   **→ (walk 18) inventory's HoldReconciliationService leased too** — all three janitors now
   one-replica-per-tick; bonus latent find: its scheduled path self-invoked `@Transactional`
   (proxy-bypassed, documented at the call site). §9 breaks-first #3 fully closed.
4. **Real gateway shape** — webhook endpoint + signature verify + async confirm + daily reconciliation
   against the gateway ledger (the "no lost money" soul needs an external-truth check).
   **→ receiver half ✅ SHIPPED (walk 26):** `POST /webhooks/gateway` — Stripe-scheme HMAC over the
   RAW body (`"<ts>.<body>"`), ±300s replay window, constant-time compare, 401-before-parse,
   ack-generously (unknown types/refs logged + 200 — non-2xx means infinite redelivery), state
   changes through `applyGatewayEvent` (idempotent; contradictions = `webhook_state_conflict`
   reconciliation items, never force-applied). openssl-parity drilled + Postman signed request.
   **→ reconciliation half ✅ SHIPPED (walk 27):** `ReconciliationService` — our books vs the
   gateway's ledger, daily (leased via `scheduler_locks`, 5-min lease) + on-demand
   `GET /payments/reconciliation`. The gateway-side truth comes from `GatewayLedger` (a separate
   port — auditing ≠ moving money) fed by `LedgerRecordingGateway`, a DECORATOR the factory wraps
   around every adapter (records successes only; a thrown capture never happened money-wise).
   Three discrepancy classes, worst first: MISSING_AT_GATEWAY (we say captured, gateway disagrees),
   UNRECORDED_LOCALLY (gateway captured, our books don't — the missed-webhook/crash gap),
   ORPHAN_AT_GATEWAY. **Report, never auto-fix** — two money ledgers disagreeing is a human's call
   (same posture as webhook_state_conflict). Honest: the in-memory ledger resets on restart and is
   single-replica (a real gateway's transactions API is durable+global — the comparison logic is
   the part that transfers). **§9 change #4 now CLOSED end-to-end** (webhook receiver + async
   confirm + reconciliation).
5. **p99 + saga-step metrics before scale** (→ **Week 11**) — you cannot tune what you can't see;
   the narration `/ops/llm` pattern is the template.

*(Interview deposit: `interview-prep/HLD.md` — "review a booking system like a Staff Engineer".)*

---

*Roadmap version 1.1 — Phase 1 closed + reviewed (§9). Progressively evolve karega.*

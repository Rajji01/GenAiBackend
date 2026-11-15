# RUNBOOK.md — ticketing on-call one-pager (§3-14 walk 48)

**Who this is for:** the on-call engineer at 3am. Every check below is a SHIPPED endpoint,
log line, or redis-cli command — nothing speculative. Narration's twin: `narration-enrichment/RUNBOOK.md`.

**The stack:** inventory :8081 · booking :8082 · payment :8083 · notification :8084,
Postgres + Redis in Docker (services run on host — §7). Correlation id rides every hop
(`X-Correlation-Id`); grep it FIRST, across services.

---

## First 5 minutes

1. `curl -s localhost:808{1,2,3,4}/actuator/health` — which service is down? (Note:
   notification stays UP with Redis down — its Redis health indicator is deliberately off.)
2. One failing booking: `GET /bookings/{id}` — the saga status tells you WHERE it stopped
   (`SEATS_HELD` = payment hop; `PAYMENT_INITIATED` = capture/confirm hop).
3. Grep the correlation id across all four logs — the hop that logged last is the hop that died.
4. Redis alive? `docker exec <redis> redis-cli PING`. Postgres: `docker exec <pg> pg_isready`.

## Symptom → check → action

| # | Symptom | Check (shipped) | Action / what self-heals |
|---|---|---|---|
| 1 | Bookings stuck in `SEATS_HELD` / `PAYMENT_INITIATED` | service logs for `recovery_start` lines; the sweep runs every 60s (leased — exactly one replica) | **Self-heals**: the recovery sweep rolls dangling sagas back (holds released, payment-failed rolled back). Only page if the SAME booking id recycles every sweep — that's a poison saga, read its correlation trail. |
| 2 | Notifications stopped | `XLEN ticketing.events` → producing? `XPENDING ticketing.events notification-service` → delivered-not-done? `XLEN ticketing.events.dlq` → parked poison | Producer quiet → check booking's outbox (below). Pending high on ONE consumer = dead replica (**self-heals**: takeover steals >30s-idle entries). **DLQ growth is the ONE thing that pages** — each entry carries dlqReason + delivery count. |
| 3 | Outbox lag (events written, never published) | `SELECT count(*) FROM outbox_events WHERE published_at IS NULL;` + booking logs `event_publish_failed` | Transport down → rows wait, un-stamped; **self-heals on transport recovery** (at-least-once + consumer dedup absorbs the replay burst). Growing with transport UP = check the publisher tick logs. |
| 4 | 429s spiking on POST /bookings | Is it ONE client? `redis-cli GET rl:bookings:<clientId>` (bucket state) | One client = the limiter doing its job (scalper/loop). ALL clients during a sale = flip the **waiting room** on (`BOOKING_WR_ENABLED=true`) instead of raising the bucket — sequencing beats rationing for honest crowds. |
| 5 | 503s on POST /bookings | `booking_load_shed` log lines; cap = `booking.shed.inflight-cap` (16) | The shed is protecting the saga path from a slow downstream — find WHICH hop is slow (step 2/3 above) **before** touching the cap. Raising the cap under a slow downstream just parks more threads. |
| 6 | Waiting room "stuck" (nobody admitted) | `redis-cli GET wr:head` / `GET wr:tail`; booking logs `waiting_room_released` per tick | Head not moving = releaser tick not firing: check the `scheduler_locks` row `waiting-room-release` (a crashed holder frees in <1s lease). Redis down = **fail-open** (everyone admitted; shed+bucket still guard) — that's designed, not a bug. |
| 7 | Payment says CAPTURED, gateway says otherwise (or vice versa) | `GET /payments/reconciliation` — 3 classes: MISSING_AT_GATEWAY / UNRECORDED_LOCALLY / ORPHAN_AT_GATEWAY | **Report-never-auto-fix** by design: each row is a human decision (money!). `webhook_state_conflict` log lines are the same posture — a contradiction is never force-applied. |
| 8 | Webhook replays flooding logs | payment logs: `duplicate_event` count | **Self-heals**: the `webhook_events` ledger acks replays without touching the state machine. Page only on `webhook_state_conflict` — that's a genuine contradiction (see #7). |
| 9 | Seat availability looks stale | 3s TTL + jitter on `avail:<showId>`; `availability_cache_degraded` logs | Staleness ≤ TTL is designed; truth is enforced at hold/confirm (stale read = clean 409, never an oversell). Redis down = reads go to the DB, slower never wronger. |
| 10 | Whole stack sick after a deploy/restart | Flyway: each service logs its migration state at boot; `ddl-auto: validate` fails LOUDLY on drift | A validate failure at boot = schema vs entity drift — fix with a NEW `V<N+1>__` migration, never by editing shipped ones (§3-10). |

## What this platform will NOT do (ghost-hunting killer)

- **Oversell a seat** — two-tier defense (Redis SETNX lease + `@Version` CAS); the cache
  cannot override the DB truth.
- **Lose money silently** — CAPTURED is terminal with the refund path as its only exit;
  reconciliation reports every mismatch; conflicts are logged, never force-applied.
- **Lose an event** — outbox rows survive transport outages; at-least-once × dedup-by-event_id;
  poison parks VISIBLY in the DLQ with a reason.
- **Lock the front door on a Redis outage** — limiter and waiting room fail OPEN by design;
  the shed (in-process) is the backstop that cannot be taken out by Redis.
- **Auto-heal a money contradiction** — #7/#8 page a human on purpose.

## Escalation packet

The correlation id + the four services' log slices around it, `GET /bookings/{id}` body,
the `XPENDING`/DLQ counts (if event-shaped), and the reconciliation report (if money-shaped).
Then escalate to the platform team with WHICH hop died, not just "booking failed".

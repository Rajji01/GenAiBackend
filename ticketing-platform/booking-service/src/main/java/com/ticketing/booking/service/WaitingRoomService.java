package com.ticketing.booking.service;

import com.ticketing.booking.config.BookingProperties;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.core.io.ClassPathResource;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.script.DefaultRedisScript;
import org.springframework.scripting.support.ResourceScriptSource;
import org.springframework.stereotype.Service;

import java.util.List;

// §3-14 walk 43 — VIRTUAL WAITING ROOM (ROADMAP Phase-4's crown-jewel item,
// built on local Redis exactly like the rate limiter: the AWS version swaps
// the backend, not the design).
//
// The flash-sale problem the front-door ladder can't solve alone: shed (W14)
// and the per-client bucket (Redis walk) REFUSE overload — but during a
// Coldplay drop, 50k honest users all deserve to get in EVENTUALLY, in
// arrival order, without hammering the saga path. The waiting room converts
// "thundering herd on POST /bookings" into "a counter in Redis":
//
//   enter  → one atomic Lua call assigns a queue number ONCE per client
//            (idempotent — polling /enter never re-queues you), judges it
//            against the admitted head, and on admission mints a TTL'd pass.
//   release→ a leased tick (SweepLease — one replica per tick, the walk-16
//            machinery reused) bumps `wr:head` by admitPerTick: CONTROLLED
//            RELEASE, the backend ingests at ITS pace, not the crowd's.
//   gate   → WaitingRoomFilter checks the pass on POST /bookings.
//
// Scale honesty: entrants cost O(1) Redis ops and ONE counter — 50k waiting
// users = 50k tiny keys and zero DB/saga work. That's the entire point.
//
// Failure posture: FAIL-OPEN (same reasoning chain as RedisRateLimiter —
// this guard protects capacity, and shed + the bucket are the backstops;
// a Redis outage must not turn the queue into a locked door).
@Service
public class WaitingRoomService {

    private static final Logger log = LoggerFactory.getLogger(WaitingRoomService.class);

    /** admitted=true ⇒ a pass exists; otherwise aheadOfMe/retryAfterSeconds guide polling. */
    public record EnterResult(boolean admitted, long aheadOfMe, long retryAfterSeconds) {}

    private static final EnterResult FAIL_OPEN_ADMIT = new EnterResult(true, 0, 0);

    static final String KEY_TAIL = "wr:tail";
    static final String KEY_HEAD = "wr:head";

    private final StringRedisTemplate redis;
    private final BookingProperties.WaitingRoom cfg;
    private final SweepLease lease;
    @SuppressWarnings("rawtypes")
    private final DefaultRedisScript<List> enterScript;

    public WaitingRoomService(StringRedisTemplate redis, BookingProperties props, SweepLease lease) {
        this.redis = redis;
        this.cfg = props.waitingroom();
        this.lease = lease;
        this.enterScript = new DefaultRedisScript<>();
        this.enterScript.setScriptSource(new ResourceScriptSource(
                new ClassPathResource("redis/waiting_room_enter.lua")));
        this.enterScript.setResultType(List.class);
    }

    public boolean enabled() {
        return cfg.enabled();
    }

    /** Idempotent: first call assigns a queue number, later calls re-judge the same number. */
    public EnterResult enter(String clientKey) {
        try {
            List<?> result = redis.execute(enterScript,
                    List.of("wr:pos:" + clientKey, KEY_TAIL, KEY_HEAD, "wr:pass:" + clientKey),
                    String.valueOf(cfg.positionTtlMs()),
                    String.valueOf(cfg.passTtlMs()));
            if (result == null || result.size() < 2) {
                log.warn("waiting_room_degraded_fail_open reason=unexpected_script_result");
                return FAIL_OPEN_ADMIT;
            }
            boolean admitted = ((Number) result.get(0)).longValue() == 1L;
            if (admitted) {
                return new EnterResult(true, 0, 0);
            }
            long ahead = ((Number) result.get(1)).longValue();
            // ETA from the release cadence, never a guess: ceil(ahead/perTick) ticks.
            long ticks = Math.max(1, (long) Math.ceil(ahead / (double) cfg.admitPerTick()));
            long retryAfter = Math.max(1, (ticks * cfg.tickMs()) / 1000);
            return new EnterResult(false, ahead, retryAfter);
        } catch (RuntimeException ex) {
            log.warn("waiting_room_degraded_fail_open reason={}", ex.getMessage());
            return FAIL_OPEN_ADMIT;
        }
    }

    /** The booking filter's check: does this client hold a live pass? */
    public boolean hasPass(String clientKey) {
        try {
            return Boolean.TRUE.equals(redis.hasKey("wr:pass:" + clientKey));
        } catch (RuntimeException ex) {
            log.warn("waiting_room_degraded_fail_open reason={}", ex.getMessage());
            return true; // fail-open: Redis down ≠ door locked
        }
    }

    /**
     * The controlled release — called by the scheduler. Leased so N replicas
     * admit ONCE per tick (unleased, N replicas would multiply the advertised
     * admission rate — the same multiply-by-replicas trap as an in-process
     * rate limit). Head never passes tail: admitting people who don't exist
     * would hand the NEXT entrant a free pass and skip the queue entirely.
     */
    public void releaseTick() {
        if (!cfg.enabled()) {
            return;
        }
        if (!lease.tryAcquire("waiting-room-release", java.time.Duration.ofMillis(
                Math.max(1, cfg.tickMs() - 50)))) {
            return; // another replica owns this tick
        }
        try {
            long tail = parseLong(redis.opsForValue().get(KEY_TAIL));
            long head = parseLong(redis.opsForValue().get(KEY_HEAD));
            if (head >= tail) {
                return; // nobody waiting
            }
            long admit = Math.min(cfg.admitPerTick(), tail - head);
            Long newHead = redis.opsForValue().increment(KEY_HEAD, admit);
            log.info("waiting_room_released admitted={} head={} tail={}", admit, newHead, tail);
        } catch (RuntimeException ex) {
            log.warn("waiting_room_release_skipped reason={}", ex.getMessage());
        }
    }

    private static long parseLong(String value) {
        if (value == null || value.isBlank()) {
            return 0L;
        }
        return Long.parseLong(value);
    }
}

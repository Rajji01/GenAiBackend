package com.ticketing.inventory.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.ticketing.inventory.config.InventoryProperties;
import com.ticketing.inventory.dto.SeatResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;

import java.time.Duration;
import java.util.Arrays;
import java.util.List;
import java.util.concurrent.ThreadLocalRandom;
import java.util.function.Supplier;

// §3-14 walk 21 — cache-aside on the hottest read in the platform:
// GET /shows/{id}/seats/availability. The React UI polls it every 5s per
// viewer; under a flash sale that's thousands of identical SELECTs per
// second — the §9 review's "DB pool exhausts" risk on the READ side.
// With a 3s-TTL cache, the DB sees ~1 query per show per 3s NO MATTER
// how many viewers watch (and seat-state staleness ≤ TTL — fine for a
// availability GRID whose truth is enforced at hold/confirm time anyway;
// the cache can never oversell, only mislead a click into a clean 409).
//
// The three hard parts, each handled explicitly:
//
// 1. STAMPEDE (single-flight): TTL expires under 10k concurrent pollers →
//    10k simultaneous misses → 10k identical SELECTs — the cache made the
//    spike WORSE. Defense: a tiny SETNX fill-lock per show. ONE loser-free
//    winner rebuilds the cache; losers wait ≤150ms for the winner's fill,
//    then (bounded wait, never a convoy) fall through to the DB. The lock
//    protects the DB from a herd, never a user from an answer.
// 2. INVALIDATION = DELETE after COMMIT, never update-in-place. An update
//    can race an older read and entomb pre-commit data for a full TTL;
//    deleting AFTER commit means the next fill reads the new truth.
//    (Remaining classic cache-aside race — reader loads old rows, write
//    commits+deletes, reader SETs stale — is bounded by the 3s TTL and
//    flagged, not faked away.)
// 3. DEGRADE, NEVER FAIL: any Redis trouble logs availability_cache_degraded
//    and serves straight from the DB. A cache outage makes reads slower,
//    never wronger — same posture as the narration track's semantic cache.
//
// TTL carries ±jitter so many shows cached at the same instant don't all
// expire (and refill) on the same tick.
@Service
public class AvailabilityCache {

    private static final Logger log = LoggerFactory.getLogger(AvailabilityCache.class);

    static final String KEY_PREFIX = "avail:";
    private static final String FILL_LOCK_PREFIX = "avail:fill:";
    // Lock TTL >> one SELECT, << a user's patience: a crashed winner frees
    // the fill job in 2s (the lease instinct again — never a lock without
    // an expiry).
    private static final Duration FILL_LOCK_TTL = Duration.ofSeconds(2);
    private static final int LOSER_WAIT_RETRIES = 3;
    private static final long LOSER_WAIT_MS = 50;
    private static final long JITTER_MS = 500;

    private final StringRedisTemplate redis;
    private final ObjectMapper mapper;
    private final InventoryProperties properties;

    public AvailabilityCache(StringRedisTemplate redis, ObjectMapper mapper,
                             InventoryProperties properties) {
        this.redis = redis;
        this.mapper = mapper;
        this.properties = properties;
    }

    public List<SeatResponse> getOrLoad(Long showId, Supplier<List<SeatResponse>> loader) {
        String key = KEY_PREFIX + showId;

        List<SeatResponse> cached = readCache(key);
        if (cached != null) {
            return cached;
        }

        // Miss → single-flight. TRUE = we rebuild; FALSE = someone else is
        // rebuilding (wait briefly); null = Redis is unhappy (skip straight
        // to the DB — degraded mode must not add sleep latency).
        Boolean won = tryFillLock(showId);
        if (Boolean.TRUE.equals(won)) {
            try {
                List<SeatResponse> fresh = loader.get();
                writeCache(key, fresh);
                return fresh;
            } finally {
                safeDelete(FILL_LOCK_PREFIX + showId);
            }
        }
        if (won != null) {
            // Lost the fill race — the winner's SELECT is in flight. Wait a
            // bounded beat for its SET instead of piling onto the DB.
            for (int i = 0; i < LOSER_WAIT_RETRIES; i++) {
                try {
                    Thread.sleep(LOSER_WAIT_MS);
                } catch (InterruptedException ie) {
                    Thread.currentThread().interrupt();
                    break;
                }
                cached = readCache(key);
                if (cached != null) {
                    return cached;
                }
            }
            // Winner slow or died (lock TTL will free it). Correctness over
            // protection: serve the DB rather than make the user wait more.
        }
        return loader.get();
    }

    /**
     * Drop the cached grid for a show — called from every write path that
     * changes seat state (hold / confirm / release / reconciliation free).
     * Registered AFTER COMMIT when a transaction is active: deleting before
     * commit lets a concurrent reader re-fill the cache from PRE-commit
     * rows and serve them for a full TTL. Outside a transaction (direct
     * unit wiring, the self-invoked sweep path) it deletes immediately.
     */
    public void invalidateAfterCommit(Long showId) {
        String key = KEY_PREFIX + showId;
        if (TransactionSynchronizationManager.isSynchronizationActive()) {
            TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
                @Override
                public void afterCommit() {
                    safeDelete(key);
                }
            });
        } else {
            safeDelete(key);
        }
    }

    private List<SeatResponse> readCache(String key) {
        try {
            String json = redis.opsForValue().get(key);
            if (json == null) {
                return null;
            }
            return Arrays.asList(mapper.readValue(json, SeatResponse[].class));
        } catch (Exception ex) {
            // Redis down OR a corrupt/old-shape entry — either way, a miss.
            log.warn("availability_cache_degraded op=read key={} reason={}", key, ex.getMessage());
            return null;
        }
    }

    private void writeCache(String key, List<SeatResponse> value) {
        try {
            long ttlMs = properties.cache().availabilityTtlMs()
                    + ThreadLocalRandom.current().nextLong(JITTER_MS + 1);
            redis.opsForValue().set(key, mapper.writeValueAsString(value), Duration.ofMillis(ttlMs));
        } catch (Exception ex) {
            // Failing to CACHE a result is not failing to SERVE it.
            log.warn("availability_cache_degraded op=write key={} reason={}", key, ex.getMessage());
        }
    }

    private Boolean tryFillLock(Long showId) {
        try {
            return redis.opsForValue().setIfAbsent(FILL_LOCK_PREFIX + showId, "1", FILL_LOCK_TTL);
        } catch (RuntimeException ex) {
            log.warn("availability_cache_degraded op=lock showId={} reason={}", showId, ex.getMessage());
            return null;
        }
    }

    private void safeDelete(String key) {
        try {
            redis.delete(key);
        } catch (RuntimeException ex) {
            // An undeleted avail: key self-corrects at TTL (3s); an
            // undeleted fill lock self-corrects at its own TTL (2s).
            log.warn("availability_cache_degraded op=delete key={} reason={}", key, ex.getMessage());
        }
    }
}

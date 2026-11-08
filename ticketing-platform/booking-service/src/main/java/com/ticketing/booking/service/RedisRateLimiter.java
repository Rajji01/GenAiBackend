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

// §3-14 Redis walk — the DISTRIBUTED half of the rate-limiter story.
//
// narration's token_bucket.py already proved the algorithm in-process; this
// is the same lazy-refill bucket with its state moved into Redis so that N
// booking replicas share ONE budget per client (in-process would hand every
// replica its own bucket = N× the advertised limit — the exact trap named
// in interview-prep/LLD.md Card 2 §4).
//
// The entire read-refill-spend sequence runs as ONE Lua script inside Redis
// (resources/redis/rate_limit_token_bucket.lua): Redis executes scripts
// single-threaded, so two replicas can never both spend the last token —
// atomicity by architecture, not by locks. The script also uses REDIS's
// clock (TIME), one clock for all replicas (the scheduler_locks lesson).
//
// Failure posture: FAIL-OPEN. This guard protects our own capacity from
// abuse; if Redis is down, refusing ALL bookings would turn a cache outage
// into a checkout outage (and the in-flight LoadShedFilter still bounds the
// real damage). A billing quota would make the opposite call — posture
// follows what the guard protects (LLD Card 2's fail-open/fail-closed beat).
@Service
public class RedisRateLimiter {

    private static final Logger log = LoggerFactory.getLogger(RedisRateLimiter.class);

    public record Decision(boolean allowed, long retryAfterSeconds) {}

    private static final Decision FAIL_OPEN = new Decision(true, 0);

    private final StringRedisTemplate redis;
    private final BookingProperties.RateLimit cfg;
    @SuppressWarnings("rawtypes")
    private final DefaultRedisScript<List> script;

    public RedisRateLimiter(StringRedisTemplate redis, BookingProperties props) {
        this.redis = redis;
        this.cfg = props.ratelimit();
        this.script = new DefaultRedisScript<>();
        this.script.setScriptSource(new ResourceScriptSource(
                new ClassPathResource("redis/rate_limit_token_bucket.lua")));
        this.script.setResultType(List.class);
    }

    public Decision tryAcquire(String clientKey) {
        try {
            List<?> result = redis.execute(script,
                    List.of("rl:bookings:" + clientKey),
                    String.valueOf(cfg.capacity()),
                    String.valueOf(cfg.refillPerSec()));
            if (result == null || result.size() < 2) {
                log.warn("rate_limit_degraded_fail_open reason=unexpected_script_result");
                return FAIL_OPEN;
            }
            boolean allowed = ((Number) result.get(0)).longValue() == 1L;
            if (allowed) {
                return new Decision(true, 0);
            }
            // Exact arithmetic, not a guess: the script returns the fractional
            // token balance; the wait for the next whole token is (1 - t)/rate.
            double tokens = Double.parseDouble(String.valueOf(result.get(1)));
            long retryAfter = (long) Math.ceil(Math.max(0.0, (1.0 - tokens) / cfg.refillPerSec()));
            return new Decision(false, Math.max(1, retryAfter));
        } catch (RuntimeException ex) {
            log.warn("rate_limit_degraded_fail_open reason={}", ex.getMessage());
            return FAIL_OPEN;
        }
    }
}

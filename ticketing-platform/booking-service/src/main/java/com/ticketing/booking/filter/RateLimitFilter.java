package com.ticketing.booking.filter;

import com.ticketing.booking.service.RedisRateLimiter;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;

// §3-14 Redis walk — per-client 429 on the booking write path (the §9
// review's Week-8 leg, second half of "front-door guards": walk 14's
// LoadShedFilter bounds TOTAL in-flight work, this bounds EACH CLIENT's
// request rate — a flash-sale scalper's loop exhausts its own bucket while
// honest users keep booking).
//
// Pipeline order (same ladder as narration H4: shed before quota):
//   CorrelationIdFilter(1) → LoadShedFilter(2, 503) → this(3, 429) → MVC.
// Both refusals are filter-layer and cost microseconds; the Redis hop here
// happens only for requests that already won an in-flight slot.
//
// Client identity: X-Client-Id header when present (what an API gateway
// would stamp after auth), else the remote address. Honest limit: this
// service has no auth layer, so identity is cooperative in local dev —
// in prod the gateway-authenticated principal is the key, and the header
// here is exactly where it would land.
@Component
@Order(3)
public class RateLimitFilter extends OncePerRequestFilter {

    private static final Logger log = LoggerFactory.getLogger(RateLimitFilter.class);

    private final RedisRateLimiter limiter;

    public RateLimitFilter(RedisRateLimiter limiter) {
        this.limiter = limiter;
    }

    @Override
    protected boolean shouldNotFilter(HttpServletRequest request) {
        // Same scope as the load shed: ONLY the expensive write path.
        return !("POST".equals(request.getMethod())
                && request.getRequestURI().startsWith("/bookings"));
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response,
                                    FilterChain chain) throws ServletException, IOException {
        String clientKey = clientKey(request);
        RedisRateLimiter.Decision decision = limiter.tryAcquire(clientKey);
        if (!decision.allowed()) {
            log.warn("booking_rate_limited client={} retryAfter={}s", clientKey, decision.retryAfterSeconds());
            response.setStatus(429);
            response.setHeader("Retry-After", String.valueOf(decision.retryAfterSeconds()));
            response.setContentType("application/problem+json");
            // Hand-written RFC 7807 — filter runs BEFORE MVC, the
            // GlobalExceptionHandler never sees this refusal.
            response.getWriter().write(
                    "{\"type\":\"about:blank\",\"title\":\"Too many booking attempts\"," +
                    "\"status\":429," +
                    "\"detail\":\"Per-client booking budget exhausted. Retry after "
                            + decision.retryAfterSeconds() + "s.\"}");
            return;
        }
        chain.doFilter(request, response);
    }

    private String clientKey(HttpServletRequest request) {
        String header = request.getHeader("X-Client-Id");
        if (header != null && !header.isBlank()) {
            return header.trim();
        }
        return request.getRemoteAddr();
    }
}

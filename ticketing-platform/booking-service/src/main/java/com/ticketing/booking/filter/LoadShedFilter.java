package com.ticketing.booking.filter;

import com.ticketing.booking.config.BookingProperties;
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
import java.util.concurrent.Semaphore;

// §3-14 ticketing walk 14 — the front door gets a bouncer.
//
// The Phase-1 Architecture Review (ROADMAP §9) ranked booking's failure
// modes: #1 under a flash sale is THREAD-POOL EXHAUSTION — the saga path is
// fully sync, so one slow downstream (inventory or payment) parks every
// Tomcat worker on a blocked saga, and then EVERYTHING 503s, including
// cheap GETs. The classic metastable overload.
//
// The fix is the same one the narration track shipped as Hardening H4: a
// bounded in-flight counter on the EXPENSIVE path only. Overflow is refused
// in MICROSECONDS with 503 + Retry-After — a fast honest "no" beats a slow
// death, and the workers that remain keep real bookings flowing. Reads
// (GET /bookings/{id}) are deliberately NOT capped: they're cheap, and
// during an incident the one thing you want users doing is polling status
// instead of re-submitting bookings.
//
// Semaphore, not a counter: tryAcquire/release gives the atomic
// check-and-claim in one call, and `finally` guarantees the slot returns on
// EVERY path — a leaked slot is a silent permanent capacity cut (the worst
// shed bug; same note as narration's load_shed.py).
//
// Honest limits (rule 3-6): in-process (each replica gets its own cap —
// that's actually the CORRECT scaling behavior for an in-flight bound,
// unlike a rate limit), and the cap (16) is a starting point to be tuned
// against the real thread pool size + saga p95 once Week-4/5 load numbers
// exist — "measured, then tuned", the Week-2 timeout discipline.
@Component
@Order(2) // after CorrelationIdFilter(1): even a shed 503 carries the trace id
public class LoadShedFilter extends OncePerRequestFilter {

    private static final Logger log = LoggerFactory.getLogger(LoadShedFilter.class);

    private final Semaphore inflight;

    public LoadShedFilter(BookingProperties props) {
        this.inflight = new Semaphore(props.shed().inflightCap());
    }

    @Override
    protected boolean shouldNotFilter(HttpServletRequest request) {
        // Cap ONLY the expensive write path: POST /bookings (the saga).
        return !("POST".equals(request.getMethod())
                && request.getRequestURI().startsWith("/bookings"));
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response,
                                    FilterChain chain) throws ServletException, IOException {
        if (!inflight.tryAcquire()) {
            log.warn("booking_load_shed inflight_cap_reached");
            response.setStatus(HttpServletResponse.SC_SERVICE_UNAVAILABLE);
            response.setHeader("Retry-After", "1");
            // RFC 7807 shape, hand-written because this runs BEFORE MVC —
            // GlobalExceptionHandler never sees a filter-level refusal.
            response.setContentType("application/problem+json");
            response.getWriter().write(
                    "{\"type\":\"about:blank\",\"title\":\"Service at capacity\"," +
                    "\"status\":503," +
                    "\"detail\":\"Booking intake is at capacity (load shed). Retry shortly.\"}");
            return;
        }
        try {
            chain.doFilter(request, response);
        } finally {
            inflight.release();
        }
    }
}

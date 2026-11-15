package com.ticketing.booking.filter;

import com.ticketing.booking.service.WaitingRoomService;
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

// §3-14 walk 43 — the waiting room's GATE on the booking write path.
//
// Front-door ladder, complete (each rung a different threat):
//   CorrelationIdFilter(1) → LoadShedFilter(2, 503: TOTAL in-flight)
//   → RateLimitFilter(3, 429: PER-CLIENT rate) → THIS(4, 429: sale-day
//   ARRIVAL ORDER) → MVC.
// Shed protects the process, the bucket punishes the scalper's loop, the
// waiting room sequences the honest crowd. OFF by default
// (booking.waitingroom.enabled=false) — outside a sale window this filter
// adds exactly one boolean check.
//
// Refusal is 429 + Retry-After pointing at POST /waiting-room/enter: the
// client's next move is to (re)join the queue, not to retry the booking.
@Component
@Order(4)
public class WaitingRoomFilter extends OncePerRequestFilter {

    private static final Logger log = LoggerFactory.getLogger(WaitingRoomFilter.class);

    private final WaitingRoomService waitingRoom;

    public WaitingRoomFilter(WaitingRoomService waitingRoom) {
        this.waitingRoom = waitingRoom;
    }

    @Override
    protected boolean shouldNotFilter(HttpServletRequest request) {
        return !waitingRoom.enabled()
                || !("POST".equals(request.getMethod())
                && request.getRequestURI().startsWith("/bookings"));
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response,
                                    FilterChain chain) throws ServletException, IOException {
        String clientKey = clientKey(request);
        if (waitingRoom.hasPass(clientKey)) {
            chain.doFilter(request, response);
            return;
        }
        log.info("booking_waiting_room_blocked client={}", clientKey);
        response.setStatus(429);
        response.setHeader("Retry-After", "1");
        response.setContentType("application/problem+json");
        response.getWriter().write(
                "{\"type\":\"about:blank\",\"title\":\"Waiting room is active\"," +
                "\"status\":429," +
                "\"detail\":\"A sale is in progress. Join the queue via POST /waiting-room/enter; " +
                "book once admitted=true.\"}");
    }

    private String clientKey(HttpServletRequest request) {
        String header = request.getHeader("X-Client-Id");
        if (header != null && !header.isBlank()) {
            return header.trim();
        }
        return request.getRemoteAddr();
    }
}

package com.ticketing.booking.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

import java.time.Duration;

// Typed config for booking-service's outgoing HTTP + async concerns.
// Additions: Week 3 = payment + outbox + recovery; Week 3 Day 5 =
// notification (the new HTTP-push EventBus target).
@ConfigurationProperties(prefix = "booking")
public record BookingProperties(
        Inventory inventory,
        Payment payment,
        Notification notification,
        Outbox outbox,
        Recovery recovery,
        Shed shed,
        RateLimit ratelimit,
        WaitingRoom waitingroom
) {

    public BookingProperties {
        // The existing YAML has no `booking.shed` block — Spring binds the
        // whole nested record to null in that case, and the inner compact
        // constructor never runs. Default it here so the filter can trust
        // `shed().inflightCap()` unconditionally.
        if (shed == null) shed = new Shed(0);
        if (ratelimit == null) ratelimit = new RateLimit(0, 0);
        if (waitingroom == null) waitingroom = new WaitingRoom(false, 0, 0, 0, 0);
    }

    // §3-14 walk 43 — the virtual waiting room (ROADMAP Phase-4, local-Redis
    // twin). DISABLED by default: outside a sale window the gate adds one
    // boolean check and the releaser returns immediately. admitPerTick ×
    // (1000/tickMs) = the advertised admission rate the saga path actually
    // ingests at; passTtl = the window an admitted user has to finish
    // booking; positionTtl = how long an abandoned queue spot survives.
    public record WaitingRoom(boolean enabled, int admitPerTick, long tickMs,
                              long passTtlMs, long positionTtlMs) {
        public WaitingRoom {
            if (admitPerTick <= 0) admitPerTick = 50;
            if (tickMs <= 0) tickMs = 1000;
            if (passTtlMs <= 0) passTtlMs = 300_000;      // 5 min to book
            if (positionTtlMs <= 0) positionTtlMs = 3_600_000; // 1 h queue spot
        }
    }

    // §3-14 Redis walk — per-client token bucket on POST /bookings, state in
    // REDIS (shared across replicas; an in-process budget would multiply the
    // limit by the replica count). Capacity = honest burst (a user confirming
    // a group booking fires a few posts); refill = sustained ceiling. A
    // scripted scalper replaying POST in a loop exhausts only ITS bucket.
    public record RateLimit(int capacity, double refillPerSec) {
        public RateLimit {
            if (capacity <= 0) capacity = 10;
            if (refillPerSec <= 0) refillPerSec = 2.0;
        }
    }

    // §3-14 ticketing walk 14 — the front-door in-flight cap (the Phase-1
    // Architecture Review's Staff-Engineer change #2). Sized like the
    // narration track's H4 cap: small enough that a saturated saga path
    // refuses in microseconds instead of parking every Tomcat thread on a
    // slow downstream. Null-safe like every record here: a missing
    // `booking.shed.*` block means defaults, never an NPE at startup.
    public record Shed(int inflightCap) {
        public Shed {
            if (inflightCap <= 0) inflightCap = 16;
        }
    }

    public record Inventory(String baseUrl, Duration timeout) {
        public Inventory {
            if (baseUrl == null || baseUrl.isBlank()) baseUrl = "http://localhost:8081";
            if (timeout == null) timeout = Duration.ofSeconds(3);
        }
    }

    public record Payment(String baseUrl, Duration timeout) {
        public Payment {
            if (baseUrl == null || baseUrl.isBlank()) baseUrl = "http://localhost:8083";
            if (timeout == null) timeout = Duration.ofSeconds(5);
        }
    }

    // Week 3 Day 5 — EventBus HTTP push target. Short timeout: if
    // notification is slow the outbox poller will just retry next tick.
    public record Notification(String baseUrl, Duration timeout) {
        public Notification {
            if (baseUrl == null || baseUrl.isBlank()) baseUrl = "http://localhost:8084";
            if (timeout == null) timeout = Duration.ofSeconds(2);
        }
    }

    // §3-14 walk 20 — transport selects the EventBus impl: "http" (Week 3
    // webhook, default) or "stream" (Redis Streams XADD → consumer groups).
    // The seam itself is the design; see outbox/EventBus.java.
    public record Outbox(long pollIntervalMs, int retentionDays, String transport) {
        public Outbox {
            if (pollIntervalMs <= 0) pollIntervalMs = 2000;
            if (retentionDays <= 0) retentionDays = 30;
            if (transport == null || transport.isBlank()) transport = "http";
        }
    }

    public record Recovery(long sweepIntervalMs) {
        public Recovery {
            if (sweepIntervalMs <= 0) sweepIntervalMs = 60_000;
        }
    }
}

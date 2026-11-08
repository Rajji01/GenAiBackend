package com.ticketing.inventory.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

// Typed, IDE-autocompletable config, bound from the `inventory.*` tree in
// application.yml. Deliberately scoped to just the hold TTL — the one
// config value actual business logic (HoldService) needs to read.
// Reconciliation's `enabled`/`interval-ms` stay as raw ${...} placeholders
// on @ConditionalOnProperty/@Scheduled instead of living here too: both
// of those are framework annotations evaluated before any
// @ConfigurationProperties bean exists to inject, so wrapping them in
// this class would just be a second, unused way to read the same
// property — indirection with no reader.
@ConfigurationProperties(prefix = "inventory")
public record InventoryProperties(Hold hold, Cache cache) {

    public InventoryProperties {
        // A missing `inventory.cache` block binds the record to null —
        // default it (the booking-service BookingProperties pattern).
        if (cache == null) cache = new Cache(0);
    }

    public record Hold(long ttlSeconds) {
    }

    // §3-14 walk 21 — availability cache-aside TTL. Short on purpose: the
    // grid may be stale up to this long (plus the classic refill race),
    // and 3s is invisible next to the UI's 5s poll. Bigger TTL = fewer DB
    // hits but a grid that lies longer after a flash-sale burst.
    public record Cache(long availabilityTtlMs) {
        public Cache {
            if (availabilityTtlMs <= 0) availabilityTtlMs = 3000;
        }
    }
}

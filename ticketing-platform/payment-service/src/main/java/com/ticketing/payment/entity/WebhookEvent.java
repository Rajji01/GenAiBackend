package com.ticketing.payment.entity;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

import java.time.Instant;

// One row per PROCESSED gateway webhook event (V4 migration, walk 34).
// Purpose: distinguish a REDELIVERY (seen event_id → ack, no state-machine
// involvement) from a CONTRADICTION (fresh event that disagrees with our
// state → webhook_state_conflict, a human-chased reconciliation item).
// Recorded best-effort AFTER the state tx commits — the state machine
// stays the correctness story; this table is the fast-path + the
// disambiguator, never the only guard.
@Entity
@Table(name = "webhook_events")
public class WebhookEvent {

    @Id
    @Column(name = "event_id", length = 128)
    private String eventId;

    @Column(name = "event_type", nullable = false, length = 64)
    private String eventType;

    @Column(name = "gateway_ref", nullable = false, length = 128)
    private String gatewayRef;

    @Column(name = "result", nullable = false, length = 32)
    private String result;

    @Column(name = "received_at", nullable = false)
    private Instant receivedAt;

    protected WebhookEvent() {
        // JPA no-arg.
    }

    public WebhookEvent(String eventId, String eventType, String gatewayRef, String result) {
        this.eventId = eventId;
        this.eventType = eventType;
        this.gatewayRef = gatewayRef;
        this.result = result;
        this.receivedAt = Instant.now();
    }

    public String getEventId() { return eventId; }
    public String getEventType() { return eventType; }
    public String getGatewayRef() { return gatewayRef; }
    public String getResult() { return result; }
    public Instant getReceivedAt() { return receivedAt; }
}

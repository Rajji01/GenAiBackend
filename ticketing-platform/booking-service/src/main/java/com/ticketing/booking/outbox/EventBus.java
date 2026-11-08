package com.ticketing.booking.outbox;

// §3-14 walk 20 — EventBus is now a CONTRACT, not a class. The outbox
// poller never cared HOW an event leaves the process; it cares only that
// publish() either definitely handed the event to the transport or threw
// (so the row stays unpublished and the next tick retries). Two transports
// honor that contract today:
//
//   - HttpEventBus (default)      — Week 3's direct webhook POST to
//                                   notification-service. Point-to-point:
//                                   ONE consumer, coupled to its URL.
//   - RedisStreamEventBus         — XADD to the `ticketing.events` stream.
//     (booking.outbox.transport=    Fan-out-capable: ANY number of consumer
//      stream)                      GROUPS can read the same event at their
//                                   own pace; booking doesn't know they
//                                   exist. This is the Kafka shape, grown
//                                   locally on the Redis we already run.
//
// Why an interface and not a config flag inside one class: the transports
// fail differently (HTTP: connect/read timeout; stream: Redis down) and
// will diverge further (broker DLQ, partition keys). The SEAM is the
// design decision; each impl stays honest about its own failure mode.
// Phase 3's SNS publisher becomes a third impl — every caller unchanged.
public interface EventBus {

    /**
     * Hand one outbox event to the transport. MUST throw on failure —
     * swallowing an error here would stamp the row published without
     * anyone having received it (the silent-loss bug the outbox pattern
     * exists to prevent).
     */
    void publish(String eventId, String eventType, String payload);
}

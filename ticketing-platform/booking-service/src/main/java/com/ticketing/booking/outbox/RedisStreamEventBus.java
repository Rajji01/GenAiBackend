package com.ticketing.booking.outbox;

import com.ticketing.booking.filter.CorrelationIdFilter;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.slf4j.MDC;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.data.redis.connection.stream.RecordId;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Component;

import java.util.LinkedHashMap;
import java.util.Map;

// §3-14 walk 20 — the Kafka-shaped transport, grown on the Redis we
// already run (booking.outbox.transport=stream).
//
// XADD appends the event to the `ticketing.events` stream. What that buys
// over the HTTP webhook:
//
//   1. FAN-OUT WITHOUT TOUCHING THE PUBLISHER. Each consumer GROUP gets
//      every event once; consumers inside a group split the work. Add an
//      analytics group tomorrow — this class does not change, the stream
//      does not change, notification-service does not even notice.
//   2. THE CONSUMER CAN BE DOWN. HTTP push needs notification-service UP
//      at publish time (outbox retries cover it, but every retry re-POSTs).
//      A stream holds the event; the consumer reads it when it returns —
//      the outbox row is stamped once Redis has it, not once the consumer
//      has processed it.
//   3. REPLAY. Events live in the stream (bounded below); a new consumer
//      group can start from 0 and rebuild its state. A webhook's history
//      is gone the moment the response is sent.
//
// What it does NOT buy (the honest Kafka comparison, REDIS_LAB C9):
// Redis Streams is in-memory-first — MAXLEN trims history, so "replay"
// means "recent replay", and durability is bounded by Redis persistence
// (RDB/AOF), not a distributed commit log. For this platform's scale the
// trade is right; at real BookMyShow scale the same SHAPE moves to
// Kafka/Kinesis with the producer contract unchanged — which is exactly
// why EventBus is an interface.
//
// Delivery semantics are unchanged from the HTTP transport: at-least-once.
// XADD throws → outbox row stays unpublished → next tick retries → the
// consumer's dedup-by-event_id (Week 3 Day 7) absorbs the duplicate.
@Component
@ConditionalOnProperty(name = "booking.outbox.transport", havingValue = "stream")
public class RedisStreamEventBus implements EventBus {

    private static final Logger log = LoggerFactory.getLogger(RedisStreamEventBus.class);

    // Copied-by-convention constant (no shared libs across services — §9
    // rule): notification-service's StreamEventConsumer reads this same
    // name. The stream is the contract now, not a URL.
    public static final String STREAM_KEY = "ticketing.events";

    // Bound the stream or it grows forever (Redis is RAM). `~` approximate
    // trimming lets Redis trim in whole macro-nodes — O(1) amortized,
    // instead of exact-count surgery on every add.
    private static final long MAXLEN = 10_000;

    private final StringRedisTemplate redis;

    public RedisStreamEventBus(StringRedisTemplate redis) {
        this.redis = redis;
    }

    @Override
    public void publish(String eventId, String eventType, String payload) {
        Map<String, String> fields = new LinkedHashMap<>();
        fields.put("eventId", eventId);
        fields.put("eventType", eventType);
        fields.put("payload", payload);
        String cid = MDC.get(CorrelationIdFilter.MDC_KEY);
        if (cid != null) {
            // The stream entry carries the trace the same way the HTTP
            // header did — correlation must survive the transport swap.
            fields.put("correlationId", cid);
        }
        try {
            RecordId id = redis.opsForStream().add(STREAM_KEY, fields);
            redis.opsForStream().trim(STREAM_KEY, MAXLEN, true);
            log.info("event_published transport=stream eventId={} type={} recordId={}",
                    eventId, eventType, id);
        } catch (RuntimeException ex) {
            // Same contract as HTTP: throw, so the outbox row stays
            // unpublished and the next tick retries. Redis being down
            // delays notifications; it never loses them.
            log.warn("event_publish_failed transport=stream eventId={} type={} reason={}",
                    eventId, eventType, ex.getMessage());
            throw ex;
        }
    }
}

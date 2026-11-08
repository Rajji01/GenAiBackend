package com.ticketing.notification.stream;

import com.ticketing.notification.dto.ReceiveEventRequest;
import com.ticketing.notification.filter.CorrelationIdFilter;
import com.ticketing.notification.service.NotificationService;
import jakarta.annotation.PostConstruct;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.slf4j.MDC;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.data.redis.connection.RedisConnection;
import org.springframework.data.redis.connection.stream.Consumer;
import org.springframework.data.redis.connection.stream.MapRecord;
import org.springframework.data.redis.connection.stream.ReadOffset;
import org.springframework.data.redis.connection.stream.StreamOffset;
import org.springframework.data.redis.connection.stream.StreamReadOptions;
import org.springframework.data.redis.core.RedisCallback;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.lang.management.ManagementFactory;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;

// §3-14 walk 20 — the other end of booking's RedisStreamEventBus
// (enable with notification.stream.enabled=true; the HTTP webhook at
// /notifications/receive keeps working regardless — same service, two
// intakes, ONE idempotent core).
//
// CONSUMER GROUP semantics (the Kafka-shaped part, in Redis commands):
//   XGROUP CREATE  — the group remembers ONE cursor (last-delivered-id)
//                    shared by all its consumers. Two notification
//                    replicas = two consumers in ONE group = each event
//                    delivered to exactly one of them (work SPLITS).
//                    A second group (analytics) gets its own cursor =
//                    every event again (fan-out ACROSS groups).
//   XREADGROUP '>' — "new, never-delivered-to-this-group entries"; Redis
//                    moves each delivered entry into this consumer's PEL
//                    (Pending Entries List) — delivered is NOT done.
//   XACK           — "done"; removes the entry from the PEL. We ack ONLY
//                    after NotificationService.receive() committed. Crash
//                    between delivery and ack → the entry stays pending.
//   XREADGROUP '0' — re-reads THIS consumer's own PEL from the start:
//                    our crash-recovery pass, run before new work each
//                    tick, so an un-acked event is retried, not leaked.
//
// Why at-least-once still holds end-to-end: a retry (ours, or booking's
// outbox re-XADD) lands in receive(), whose dedup-by-event_id (Week 3
// Day 7) absorbs it. The stream changed the TRANSPORT; the idempotent
// consumer stays the correctness story — exactly the lesson from the
// HTTP era, unchanged.
//
// Honest limits (flagged, not faked — §3-7):
//   - A consumer that dies PERMANENTLY strands its PEL (we re-read only
//     our OWN pending). Real fix = XAUTOCLAIM sweep stealing entries idle
//     > N ms — a future walk; locally, restarting with the same consumer
//     name recovers (name = host:pid, stable per process lifetime only).
//   - A record that FAILS persistently (DB down) retries every tick
//     forever — correct for outages, unbounded for true poison. Real fix
//     = park-after-N-deliveries using XPENDING's delivery counter.
//   - MALFORMED records (missing eventId/type/payload) are the one case
//     we do NOT retry: retrying can't fix a shape problem. They're copied
//     to `ticketing.events.dlq` (a stream as its own dead-letter queue)
//     and acked — visible via XLEN/XRANGE, never poisoning the tick.
@Component
@ConditionalOnProperty(name = "notification.stream.enabled", havingValue = "true")
public class StreamEventConsumer {

    private static final Logger log = LoggerFactory.getLogger(StreamEventConsumer.class);

    // Copied-by-convention from booking's RedisStreamEventBus (no shared
    // libs across services — the stream name IS the wire contract).
    static final String STREAM_KEY = "ticketing.events";
    static final String DLQ_KEY = "ticketing.events.dlq";
    static final String GROUP = "notification-service";
    private static final int BATCH = 10;

    private final StringRedisTemplate redis;
    private final NotificationService service;
    // host:pid — unique per process, stable across ticks, so a restart of
    // the SAME process identity re-reads its own PEL.
    private final String consumerName = ManagementFactory.getRuntimeMXBean().getName();

    public StreamEventConsumer(StringRedisTemplate redis, NotificationService service) {
        this.redis = redis;
        this.service = service;
    }

    @PostConstruct
    void ensureGroup() {
        try {
            // Low-level call for the mkStream flag: creates the (empty)
            // stream AND the group in one atomic step, so the consumer can
            // boot BEFORE the producer has ever published — order-free
            // deploys. BUSYGROUP (group already exists — another replica
            // won the race) lands in the catch and is fine.
            redis.execute((RedisCallback<Void>) (RedisConnection conn) -> {
                conn.streamCommands().xGroupCreate(
                        STREAM_KEY.getBytes(StandardCharsets.UTF_8),
                        GROUP, ReadOffset.from("0-0"), true);
                return null;
            });
            log.info("stream_group_ready stream={} group={} consumer={}", STREAM_KEY, GROUP, consumerName);
        } catch (RuntimeException ex) {
            // BUSYGROUP → already created (fine). Redis down → poll() will
            // keep logging loudly; we don't fail startup over an optional
            // intake (the HTTP webhook still works).
            log.info("stream_group_create_skipped reason={}", ex.getMessage());
        }
    }

    @Scheduled(fixedDelayString = "${notification.stream.poll-interval-ms:1000}")
    public void poll() {
        try {
            // Pass 1 — OUR unfinished business: entries delivered to this
            // consumer before a crash/failure and never acked.
            process(read(ReadOffset.from("0")));
            // Pass 2 — new entries for the group ('>').
            process(read(ReadOffset.lastConsumed()));
        } catch (RuntimeException ex) {
            // Redis unreachable. Nothing is lost — the stream holds the
            // backlog; next tick reads it. Degrade loudly, don't die.
            log.warn("stream_poll_failed group={} reason={}", GROUP, ex.getMessage());
        }
    }

    private List<MapRecord<String, Object, Object>> read(ReadOffset offset) {
        List<MapRecord<String, Object, Object>> records = redis.opsForStream().read(
                Consumer.from(GROUP, consumerName),
                StreamReadOptions.empty().count(BATCH),
                StreamOffset.create(STREAM_KEY, offset));
        return records == null ? List.of() : records;
    }

    private void process(List<MapRecord<String, Object, Object>> records) {
        for (MapRecord<String, Object, Object> record : records) {
            Map<Object, Object> f = record.getValue();
            String eventId = asString(f.get("eventId"));
            String eventType = asString(f.get("eventType"));
            String payload = asString(f.get("payload"));
            String correlationId = asString(f.get("correlationId"));

            if (isBlank(eventId) || isBlank(eventType) || isBlank(payload)) {
                // Shape problem — retrying can't fix it. Park in the DLQ
                // stream + ack, so one bad record never wedges the tick.
                deadLetter(record);
                continue;
            }

            if (correlationId != null) {
                // Same trace-restore move as booking's outbox poller: the
                // id captured at write time rides the stream entry.
                MDC.put(CorrelationIdFilter.MDC_KEY, correlationId);
            }
            try {
                service.receive(new ReceiveEventRequest(eventId, eventType, payload), correlationId);
                redis.opsForStream().acknowledge(STREAM_KEY, GROUP, record.getId());
                log.info("stream_event_consumed recordId={} eventId={} type={}",
                        record.getId(), eventId, eventType);
            } catch (RuntimeException ex) {
                // NO ack — the entry stays in our PEL; pass 1 retries it
                // next tick. Transient DB trouble heals itself this way.
                log.warn("stream_event_failed recordId={} eventId={} reason={} (stays pending)",
                        record.getId(), eventId, ex.getMessage());
            } finally {
                MDC.remove(CorrelationIdFilter.MDC_KEY);
            }
        }
    }

    private void deadLetter(MapRecord<String, Object, Object> record) {
        try {
            java.util.LinkedHashMap<String, String> copy = new java.util.LinkedHashMap<>();
            record.getValue().forEach((k, v) -> copy.put(String.valueOf(k), String.valueOf(v)));
            copy.put("dlqReason", "malformed");
            copy.put("srcRecordId", record.getId().getValue());
            redis.opsForStream().add(DLQ_KEY, copy);
            redis.opsForStream().acknowledge(STREAM_KEY, GROUP, record.getId());
            log.warn("stream_event_dead_lettered recordId={} dlq={}", record.getId(), DLQ_KEY);
        } catch (RuntimeException ex) {
            // DLQ write failed → do NOT ack; the record stays pending and
            // we try the park again next tick. Never drop silently.
            log.warn("stream_dlq_failed recordId={} reason={}", record.getId(), ex.getMessage());
        }
    }

    private static String asString(Object o) {
        return o == null ? null : String.valueOf(o);
    }

    private static boolean isBlank(String s) {
        return s == null || s.isBlank();
    }
}

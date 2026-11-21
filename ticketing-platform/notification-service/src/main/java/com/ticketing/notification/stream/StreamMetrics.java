package com.ticketing.notification.stream;

import io.micrometer.core.instrument.Gauge;
import io.micrometer.core.instrument.MeterRegistry;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Component;

// §3-14 walk 55 — the stream's two H14 gauges, scrape-time XLEN reads:
//   ticketing_stream_length      = ticketing.events backlog (producer side)
//   ticketing_stream_dlq_length  = parked poison — THE ONE THAT PAGES
//     (RUNBOOK row 2 / FDE S4: everything else on the stream self-heals;
//      DLQ growth is the single human-page signal, now alertable as
//      `ticketing_stream_dlq_length > 0`).
//
// Degrade posture: Redis down → -1, never an exception. -1 (not 0, not a
// gap) is deliberate here, unlike OutboxMetrics' NaN-gap: notification
// treats Redis as an OPTIONAL intake (its health indicator is off by
// design), so "can't see the stream" must stay visibly distinct from
// "stream is empty" on the same always-up scrape — a negative value is
// unmistakable on a length panel and alert rules can single it out.
@Component
public class StreamMetrics {

    private final StringRedisTemplate redis;

    public StreamMetrics(MeterRegistry registry, StringRedisTemplate redis) {
        this.redis = redis;
        Gauge.builder("ticketing_stream_length", this,
                        m -> m.streamLength(StreamEventConsumer.STREAM_KEY))
                .description("XLEN of ticketing.events (producer backlog); -1 = Redis unreachable.")
                .register(registry);
        Gauge.builder("ticketing_stream_dlq_length", this,
                        m -> m.streamLength(StreamEventConsumer.DLQ_KEY))
                .description("XLEN of ticketing.events.dlq (parked poison - the one that pages); "
                        + "-1 = Redis unreachable.")
                .register(registry);
    }

    private double streamLength(String key) {
        try {
            Long size = redis.opsForStream().size(key);
            return size == null ? -1 : size;
        } catch (RuntimeException ex) {
            return -1; // optional intake: unreadable != empty, and never an exception at scrape
        }
    }
}

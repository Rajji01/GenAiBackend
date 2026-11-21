package com.ticketing.booking.metrics;

import com.ticketing.booking.outbox.OutboxRepository;
import io.micrometer.core.instrument.Gauge;
import io.micrometer.core.instrument.MeterRegistry;
import org.springframework.stereotype.Component;

// §3-14 walk 55 — the first BUSINESS metric on the Java track (walk 49 gave
// us JVM/HTTP for free; this is the number those can't see — H14's point:
// "a system can serve every request beautifully while its async half
// silently drowns"). ticketing_outbox_unpublished is the outbox LAG:
// rising with the transport up = publisher trouble; rising with the
// transport down = by design (rows wait, un-stamped, and drain on recovery
// — RUNBOOK row 3's self-heals story, now graphable).
//
// Gauge mechanics: the lambda runs AT SCRAPE TIME (~15s cadence), so this
// is one COUNT query per scrape on a small drained-by-design table — cheap,
// and deliberately NOT cached (a cached lag gauge that lies during the
// incident it exists for would be worse than none). If the DB is down the
// gauge throws, micrometer records NaN, and Prometheus shows a gap — a gap
// IS the honest signal there ("can't read the lag" ≠ "lag is zero").
@Component
public class OutboxMetrics {

    public OutboxMetrics(MeterRegistry registry, OutboxRepository outbox) {
        Gauge.builder("ticketing_outbox_unpublished", outbox,
                        repo -> (double) repo.countByPublishedAtIsNull())
                .description("Outbox rows written but not yet published (delivery lag). "
                        + "Self-heals on transport recovery; alert on sustained growth "
                        + "with the transport healthy.")
                .register(registry);
    }
}

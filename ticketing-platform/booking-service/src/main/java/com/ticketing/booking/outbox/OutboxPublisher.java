package com.ticketing.booking.outbox;

import com.ticketing.booking.filter.CorrelationIdFilter;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.slf4j.MDC;
import org.springframework.data.domain.PageRequest;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

import java.util.List;

// The same-process outbox poller — §3-14 walk 15 made it REPLICA-SAFE.
//
// Before this walk, two instances of booking-service would each read the
// same unpublished batch and each publish it: at-least-once + consumer
// dedup absorbed the duplicates, but the Architecture Review (ROADMAP §9)
// called it what it is — load amplification by design, firing exactly when
// the system is already hot. Now each small batch is CLAIMED with
// `FOR UPDATE SKIP LOCKED` (see OutboxRepository.claimUnpublished): two
// pollers drain disjoint rows concurrently, zero coordination service, the
// database row lock IS the lease.
//
// Design decisions worth defending:
// - CLAIM_BATCH is small (10) because the publish now happens INSIDE the
//   claiming transaction (the lock must outlive the publish to be a claim
//   at all). Holding row locks across ≤10 bounded-timeout HTTP publishes
//   (~2s cap each, booking.notification.timeout) is the price of
//   exactly-one-poller-at-a-time per row; the old code held none but
//   double-published. MAX_BATCHES_PER_TICK keeps one tick's work bounded
//   so a huge backlog degrades to "drains over several ticks", never to
//   "one infinite tick".
// - A FAILED publish leaves its row un-stamped inside the same tx — the
//   lock releases at commit, the row is visible again next tick:
//   at-least-once retry preserved exactly as before.
// - TransactionTemplate, not @Transactional-on-self-invoked-methods: the
//   old findBatch()/markPublished() were `protected @Transactional` called
//   via `this.` — Spring proxies don't see self-invocation, so those
//   annotations were silently DECORATIVE (a latent finding this walk
//   fixed). The template makes the transaction boundary explicit and
//   un-fakeable — the same reason payment-service uses writeTx().
// - Correlation-id restore per event (Week 3 Day 6) unchanged: the id
//   captured at write time rides the row across the @Scheduled boundary.
@Component
public class OutboxPublisher {

    private static final Logger log = LoggerFactory.getLogger(OutboxPublisher.class);
    private static final int CLAIM_BATCH = 10;
    private static final int MAX_BATCHES_PER_TICK = 10;

    private final OutboxRepository repo;
    private final EventBus eventBus;
    private final TransactionTemplate tx;

    public OutboxPublisher(OutboxRepository repo, EventBus eventBus,
                           PlatformTransactionManager txManager) {
        this.repo = repo;
        this.eventBus = eventBus;
        this.tx = new TransactionTemplate(txManager);
    }

    @Scheduled(fixedDelayString = "${booking.outbox.poll-interval-ms:2000}")
    public void drain() {
        for (int i = 0; i < MAX_BATCHES_PER_TICK; i++) {
            Integer claimed = tx.execute(status -> drainOneBatch());
            if (claimed == null || claimed < CLAIM_BATCH) {
                return; // backlog (or this poller's share of it) is drained
            }
        }
        // Tick budget spent with rows still pending — honest log, next tick
        // continues. Bounded work per tick beats one runaway iteration.
        log.info("outbox_drain_tick_budget_spent batches={}", MAX_BATCHES_PER_TICK);
    }

    /** Runs INSIDE one transaction: claim (SKIP LOCKED) → publish → stamp.
     *  Returns how many rows were claimed so drain() can tell "done" from
     *  "there may be more". */
    private int drainOneBatch() {
        List<OutboxEvent> batch = repo.claimUnpublished(PageRequest.of(0, CLAIM_BATCH));
        for (OutboxEvent event : batch) {
            String captured = event.getCorrelationId();
            if (captured != null) {
                MDC.put(CorrelationIdFilter.MDC_KEY, captured);
            }
            try {
                eventBus.publish(event.getEventId(), event.getEventType(), event.getPayload());
                event.markPublished(); // dirty-checked; flushed at commit
            } catch (RuntimeException ex) {
                log.warn("outbox_publish_failed eventId={} type={} reason={}",
                        event.getId(), event.getEventType(), ex.getMessage());
                // Row stays un-stamped; its lock releases at commit and the
                // next tick (any replica) retries it. Permanent failures
                // still want a real broker DLQ — Phase 3, unchanged.
            } finally {
                MDC.remove(CorrelationIdFilter.MDC_KEY);
            }
        }
        return batch.size();
    }
}

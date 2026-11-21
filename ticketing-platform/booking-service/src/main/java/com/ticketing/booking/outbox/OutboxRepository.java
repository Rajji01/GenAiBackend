package com.ticketing.booking.outbox;

import jakarta.persistence.LockModeType;
import jakarta.persistence.QueryHint;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.jpa.repository.QueryHints;

import java.time.Instant;
import java.util.List;

public interface OutboxRepository extends JpaRepository<OutboxEvent, Long> {

    // Batched drain query. Order by id so publish order matches write order
    // (best effort — event ordering across aggregates isn't a guarantee here).
    // Kept for tests/tooling; the poller now drains via claimUnpublished.
    @Query("SELECT e FROM OutboxEvent e WHERE e.publishedAt IS NULL ORDER BY e.id ASC")
    List<OutboxEvent> findUnpublished(Pageable pageable);

    // §3-14 walk 15 — the replica-safe claim (Architecture Review §9,
    // Staff-Engineer change #3). PESSIMISTIC_WRITE + lock.timeout=-2 is
    // Hibernate's spelling of `SELECT ... FOR UPDATE SKIP LOCKED` on
    // Postgres: replica A's claimed rows are INVISIBLE to replica B's
    // claim instead of blocking it — two pollers drain DISJOINT batches
    // concurrently, and the double-publish amplification the review
    // flagged ("all schedulers double-fire at 2 replicas") disappears at
    // the source instead of being absorbed downstream by consumer dedup.
    // Must run inside a transaction: the lock IS the claim, and it lives
    // exactly as long as the transaction that took it.
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @QueryHints(@QueryHint(name = "jakarta.persistence.lock.timeout", value = "-2"))
    @Query("SELECT e FROM OutboxEvent e WHERE e.publishedAt IS NULL ORDER BY e.id ASC")
    List<OutboxEvent> claimUnpublished(Pageable pageable);

    // §3-14 walk 55 — the outbox-lag gauge's source (H14's "async gauges
    // request metrics can't see"). Derived count on the published_at IS
    // NULL predicate; runs once per Prometheus scrape (~15s) — a COUNT on
    // a small, drained-by-design table, not a hot-path query.
    long countByPublishedAtIsNull();

    // Called by the nightly retention job (not implemented Week 3, but
    // the query is here for the future prune).
    @Query("SELECT e FROM OutboxEvent e WHERE e.publishedAt IS NOT NULL AND e.publishedAt < :before")
    List<OutboxEvent> findPublishedBefore(Instant before, Pageable pageable);
}

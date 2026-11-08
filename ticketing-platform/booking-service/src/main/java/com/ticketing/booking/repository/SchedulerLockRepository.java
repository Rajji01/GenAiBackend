package com.ticketing.booking.repository;

import com.ticketing.booking.entity.SchedulerLock;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface SchedulerLockRepository extends JpaRepository<SchedulerLock, String> {

    // The whole replica-safety story is this ONE atomic statement.
    //
    //  - no row yet            → INSERT wins (first ever tick)
    //  - row with expired lease → DO UPDATE's WHERE matches, update wins
    //  - row with live lease    → WHERE matches nothing, 0 rows → caller lost
    //
    // Both branches set locked_until from the DATABASE clock (now()), so
    // two replicas with skewed wall clocks still agree on who holds the
    // lease. Returns the affected-row count: 1 = lease acquired, 0 = some
    // other replica holds it. No SELECT-then-UPDATE race window exists —
    // Postgres resolves concurrent upserts on the PK internally.
    @Modifying
    @Query(value = """
            INSERT INTO scheduler_locks (name, locked_until, locked_by)
            VALUES (:name, now() + (:leaseSeconds * interval '1 second'), :lockedBy)
            ON CONFLICT (name) DO UPDATE
               SET locked_until = now() + (:leaseSeconds * interval '1 second'),
                   locked_by    = EXCLUDED.locked_by
             WHERE scheduler_locks.locked_until <= now()
            """, nativeQuery = true)
    int tryAcquire(@Param("name") String name,
                   @Param("leaseSeconds") long leaseSeconds,
                   @Param("lockedBy") String lockedBy);
}

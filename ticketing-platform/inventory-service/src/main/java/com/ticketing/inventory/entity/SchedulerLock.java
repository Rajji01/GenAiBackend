package com.ticketing.inventory.entity;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

import java.time.Instant;

// One row per named scheduled job (V2 migration). Never written through
// the entity — SchedulerLockRepository.tryAcquire does an atomic native
// upsert; this mapping exists so ddl-auto: validate covers the table and
// ops tooling can read it.
@Entity
@Table(name = "scheduler_locks")
public class SchedulerLock {

    @Id
    @Column(length = 64)
    private String name;

    @Column(name = "locked_until", nullable = false)
    private Instant lockedUntil;

    @Column(name = "locked_by", length = 128)
    private String lockedBy;

    protected SchedulerLock() {
        // JPA no-arg; rows are created by the repository upsert only.
    }

    public String getName() { return name; }
    public Instant getLockedUntil() { return lockedUntil; }
    public String getLockedBy() { return lockedBy; }
}

package com.ticketing.inventory.service;

import com.ticketing.inventory.repository.SchedulerLockRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.support.TransactionTemplate;

import java.lang.management.ManagementFactory;
import java.time.Duration;

// Hand-rolled ShedLock (§3-14 walk 18; booking + payment have the same —
// copied per service deliberately). A @Scheduled sweep calls
// tryAcquire(jobName, lease) at the top of its tick; only the replica
// whose upsert moved locked_until wins, everyone else skips the tick.
//
// Fail-closed: if the lock table is unreachable we SKIP the tick rather
// than sweep anyway — the sweep is a redundant janitor, a skipped pass
// self-heals on the next tick, and if the lock table is down the sweep's
// own DB work was doomed anyway.
@Service
public class SweepLease {

    private static final Logger log = LoggerFactory.getLogger(SweepLease.class);

    private final SchedulerLockRepository repo;
    private final TransactionTemplate tx;
    // pid@hostname — purely diagnostic, answers "WHO held it" at 3am.
    private final String owner = ManagementFactory.getRuntimeMXBean().getName();

    public SweepLease(SchedulerLockRepository repo, PlatformTransactionManager txManager) {
        this.repo = repo;
        this.tx = new TransactionTemplate(txManager);
        // Own short tx: the lease must COMMIT (be visible to other
        // replicas) before the sweep starts its real work.
        this.tx.setPropagationBehavior(TransactionDefinition.PROPAGATION_REQUIRES_NEW);
    }

    public boolean tryAcquire(String jobName, Duration lease) {
        try {
            Integer won = tx.execute(status ->
                    repo.tryAcquire(jobName, lease.toSeconds(), owner));
            boolean acquired = won != null && won == 1;
            if (!acquired) {
                log.debug("sweep_lease_lost job={}", jobName);
            }
            return acquired;
        } catch (RuntimeException ex) {
            log.warn("sweep_lease_error job={} reason={}", jobName, ex.getMessage());
            return false;
        }
    }
}

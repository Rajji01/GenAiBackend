-- V2: scheduler_locks — a ShedLock-style lease table so @Scheduled sweeps
-- run on ONE replica per tick instead of every replica (§3-14 walk 16,
-- ROADMAP §9: "double-firing schedulers").
--
-- One row per named job. A replica wins a tick by atomically moving
-- locked_until into the future — the upsert in SchedulerLockRepository
-- succeeds for exactly one caller because the WHERE clause only matches
-- an EXPIRED lease. All time arithmetic uses the DB's clock (now()),
-- so replica clock skew is irrelevant.
--
-- The sweeps stay idempotent without this lock; the lease suppresses
-- duplicate work (and duplicate downstream HTTP calls), it is not a
-- correctness requirement.

CREATE TABLE IF NOT EXISTS scheduler_locks (
    name         VARCHAR(64) PRIMARY KEY,
    locked_until TIMESTAMP WITH TIME ZONE NOT NULL,
    locked_by    VARCHAR(128)
);

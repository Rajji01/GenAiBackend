-- V2: scheduler_locks — a ShedLock-style lease table so @Scheduled sweeps
-- run on ONE replica per tick instead of every replica (§3-14 walk 16,
-- ROADMAP §9: "double-firing schedulers"). Same shape as booking-service's
-- V2 — copied per service deliberately (no shared libs across services).
--
-- A replica wins a tick by atomically moving locked_until into the
-- future; the upsert's WHERE clause only matches an EXPIRED lease, and
-- all time arithmetic uses the DB's clock (now()), so replica clock skew
-- is irrelevant. The sweep stays idempotent without the lock — the lease
-- suppresses duplicate work, it is not a correctness requirement.

CREATE TABLE IF NOT EXISTS scheduler_locks (
    name         VARCHAR(64) PRIMARY KEY,
    locked_until TIMESTAMP WITH TIME ZONE NOT NULL,
    locked_by    VARCHAR(128)
);

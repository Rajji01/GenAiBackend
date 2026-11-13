-- V4: webhook event ledger (§3-14 walk 34 — closes walk 26's flagged
-- "dedup honestly by the state machine, no event table" §3-7 compromise).
--
-- Why the state machine alone stopped being enough: it cannot tell a
-- REDELIVERY from a CONTRADICTION. A replayed capture_failed arriving
-- after the capture was applied reads as webhook_state_conflict — a
-- reconciliation item a human will chase — when it is really just the
-- gateway re-sending an event we already absorbed. One row per processed
-- event id makes that distinction structural: seen id = duplicate, ack,
-- zero state-machine involvement.
--
-- The state machine REMAINS the correctness story (defense in depth):
-- rows here are recorded best-effort AFTER the state tx commits, so a
-- crash in between simply means the redelivery takes the old idempotent
-- path. event_id is the PRIMARY KEY — a concurrent duplicate's insert
-- loses cleanly.

CREATE TABLE IF NOT EXISTS webhook_events (
    event_id    VARCHAR(128) PRIMARY KEY,
    event_type  VARCHAR(64)  NOT NULL,
    gateway_ref VARCHAR(128) NOT NULL,
    result      VARCHAR(32)  NOT NULL,
    received_at TIMESTAMP    NOT NULL DEFAULT now()
);

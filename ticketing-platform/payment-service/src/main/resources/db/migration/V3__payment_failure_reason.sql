-- V3: persist WHY a payment failed (§3-14 walk 17 — closes the flag the
-- Week-3 test pass left on Payment.markFailed, carried through walk 12).
--
-- Until now markFailed(reason) took a reason (gateway decline text,
-- "voided by caller", "authorization expired...") and dropped it on the
-- floor — the 3am question "WHY did payment 4711 fail?" had no answer in
-- the DB, only in log lines that may have rotated away. One nullable
-- column; existing FAILED rows simply have no recorded reason (honest —
-- we never knew it).

ALTER TABLE payments ADD COLUMN IF NOT EXISTS failure_reason VARCHAR(256);

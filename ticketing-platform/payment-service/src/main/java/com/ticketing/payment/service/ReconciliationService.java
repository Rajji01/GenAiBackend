package com.ticketing.payment.service;

import com.ticketing.payment.adapter.GatewayLedger;
import com.ticketing.payment.entity.Payment;
import com.ticketing.payment.entity.PaymentStatus;
import com.ticketing.payment.repository.PaymentRepository;
import lombok.RequiredArgsConstructor;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;

import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.EnumSet;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

// §3-14 walk 27 — the "no lost money" soul's EXTERNAL-truth check (§9
// change #4, second half): our books vs the gateway's ledger, compared on
// a schedule. Everything upstream (state machine, webhook, idempotency)
// prevents *known* failure shapes; reconciliation catches the shape nobody
// predicted — the crash between gateway-capture and our commit, the
// webhook that never arrived, the operator fix that touched one side.
//
// THE POSTURE: report, never auto-fix. A discrepancy means two ledgers
// about MONEY disagree — the code cannot know which one is lying, and a
// wrong auto-fix turns a visible incident into silent corruption. Same
// family as webhook_state_conflict (walk 26); reconciliation is where
// those conflicts get a daily net.
//
// Discrepancy classes (worst first):
//   MISSING_AT_GATEWAY  — we say money moved (CAPTURED/REFUND_PENDING/
//                         REFUNDED); the gateway has no capture. We may
//                         have given out tickets for money never taken.
//   UNRECORDED_LOCALLY  — gateway captured; our status disagrees. Money
//                         was taken that our books don't show (the
//                         missed-webhook / crash-after-capture gap).
//   ORPHAN_AT_GATEWAY   — the gateway holds a ref we've never heard of
//                         (a lost INSERT, or someone else's traffic on
//                         our merchant id).
@Service
@RequiredArgsConstructor
public class ReconciliationService {

    private static final Logger log = LoggerFactory.getLogger(ReconciliationService.class);

    private static final String SWEEP_JOB = "payment-reconciliation";
    // The lease only suppresses same-tick duplicates across replicas; it
    // can be much shorter than the (daily) interval.
    private static final Duration SWEEP_LEASE = Duration.ofMinutes(5);

    private static final Set<PaymentStatus> MONEY_MOVED_LOCALLY =
            EnumSet.of(PaymentStatus.CAPTURED, PaymentStatus.REFUND_PENDING, PaymentStatus.REFUNDED);
    private static final Set<GatewayLedger.LedgerState> MONEY_MOVED_AT_GATEWAY =
            EnumSet.of(GatewayLedger.LedgerState.CAPTURED, GatewayLedger.LedgerState.REFUNDED);

    private final PaymentRepository repo;
    private final GatewayLedger ledger;
    private final SweepLease sweepLease;

    public record Discrepancy(String type, String gatewayRef, String detail) {}

    public record ReconciliationReport(Instant ranAt, int paymentsChecked, int ledgerEntries,
                                       List<Discrepancy> discrepancies) {}

    @Scheduled(fixedDelayString = "${payment.reconciliation.interval-ms:86400000}")
    public void scheduledRun() {
        if (!sweepLease.tryAcquire(SWEEP_JOB, SWEEP_LEASE)) {
            return; // another replica owns this run
        }
        ReconciliationReport report = reconcileOnce();
        if (report.discrepancies().isEmpty()) {
            log.info("reconciliation_clean payments={} ledgerEntries={}",
                    report.paymentsChecked(), report.ledgerEntries());
        }
        // Discrepancies already logged line-by-line in reconcileOnce — the
        // grep-able trail is the point of the scheduled run.
    }

    /** On-demand run — GET /payments/reconciliation drives the local drill. */
    public ReconciliationReport reconcileOnce() {
        Map<String, PaymentStatus> localByRef = new HashMap<>();
        for (Payment p : repo.findAll()) {
            if (p.getGatewayRef() != null) {
                localByRef.put(p.getGatewayRef(), p.getStatus());
            }
        }
        Map<String, GatewayLedger.LedgerState> gatewayByRef = ledger.snapshot();

        List<Discrepancy> found = classify(localByRef, gatewayByRef);
        for (Discrepancy d : found) {
            log.warn("reconciliation_discrepancy type={} gatewayRef={} detail={}",
                    d.type(), d.gatewayRef(), d.detail());
        }
        return new ReconciliationReport(Instant.now(), localByRef.size(), gatewayByRef.size(), found);
    }

    /** Pure classification — no DB, no clock, standalone-verifiable. */
    static List<Discrepancy> classify(Map<String, PaymentStatus> localByRef,
                                      Map<String, GatewayLedger.LedgerState> gatewayByRef) {
        List<Discrepancy> out = new ArrayList<>();
        for (Map.Entry<String, PaymentStatus> e : localByRef.entrySet()) {
            String ref = e.getKey();
            PaymentStatus local = e.getValue();
            GatewayLedger.LedgerState gw = gatewayByRef.get(ref);
            boolean movedLocally = MONEY_MOVED_LOCALLY.contains(local);
            boolean movedAtGateway = gw != null && MONEY_MOVED_AT_GATEWAY.contains(gw);
            if (movedLocally && !movedAtGateway) {
                out.add(new Discrepancy("MISSING_AT_GATEWAY", ref,
                        "local=" + local + " gateway=" + (gw == null ? "absent" : gw)));
            } else if (movedAtGateway && !movedLocally) {
                out.add(new Discrepancy("UNRECORDED_LOCALLY", ref,
                        "local=" + local + " gateway=" + gw));
            }
        }
        for (String ref : gatewayByRef.keySet()) {
            if (!localByRef.containsKey(ref)) {
                out.add(new Discrepancy("ORPHAN_AT_GATEWAY", ref,
                        "gateway=" + gatewayByRef.get(ref) + " local=absent"));
            }
        }
        return out;
    }
}

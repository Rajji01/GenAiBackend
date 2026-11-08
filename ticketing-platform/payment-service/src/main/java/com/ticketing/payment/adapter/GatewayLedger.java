package com.ticketing.payment.adapter;

import java.util.Map;

// §3-14 walk 27 — the gateway's OWN record of what happened to the money,
// as a port (§9 change #4, second half: reconciliation needs an external
// truth to reconcile AGAINST).
//
// Deliberately a SEPARATE interface from PaymentGateway (interface
// segregation): moving money and auditing money are different concerns
// with different callers — PaymentService drives the first, the daily
// reconciliation job reads the second. A real implementation is the
// gateway's transactions/settlement API (paged, date-ranged); the local
// one is fed by a decorator around the stub adapters.
public interface GatewayLedger {

    enum LedgerState { AUTHORIZED, CAPTURED, VOIDED, REFUNDED }

    void record(String gatewayRef, LedgerState state);

    /** Snapshot: gatewayRef → latest state the gateway knows. */
    Map<String, LedgerState> snapshot();
}

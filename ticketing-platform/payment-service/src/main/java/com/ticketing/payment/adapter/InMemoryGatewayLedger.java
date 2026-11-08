package com.ticketing.payment.adapter;

import org.springframework.stereotype.Component;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

// The local stand-in for the gateway's transactions API. Fed by
// LedgerRecordingGateway (a decorator around every adapter), read by
// ReconciliationService.
//
// Honest limits (§3-6): in-memory — resets on service restart, and sees
// only THIS replica's gateway calls. That's fine for the local drill
// (one payment-service, one JVM) and exactly the part a real gateway
// makes moot: ITS ledger is durable and global, you just GET it. The
// reconciliation logic — the part worth building — doesn't change.
@Component
public class InMemoryGatewayLedger implements GatewayLedger {

    private final Map<String, LedgerState> entries = new ConcurrentHashMap<>();

    @Override
    public void record(String gatewayRef, LedgerState state) {
        if (gatewayRef != null) {
            entries.put(gatewayRef, state);
        }
    }

    @Override
    public Map<String, LedgerState> snapshot() {
        return Map.copyOf(entries);
    }
}

package com.ticketing.payment.adapter;

import com.ticketing.payment.entity.PaymentMethod;

import java.math.BigDecimal;

// §3-14 walk 27 — DECORATOR (the LLD.md catalog row, used in anger the
// same week it was written): wraps ANY PaymentGateway and mirrors every
// successful money operation into the GatewayLedger. The three stub
// adapters stay untouched — behavior layered around a core, not into it.
// The factory wraps at index time, so every caller gets the recording
// view without knowing it exists.
//
// Records only on SUCCESS (no exception / approved result): the ledger
// models what the GATEWAY believes happened, and a thrown capture never
// happened as far as money is concerned.
public final class LedgerRecordingGateway implements PaymentGateway {

    private final PaymentGateway delegate;
    private final GatewayLedger ledger;

    public LedgerRecordingGateway(PaymentGateway delegate, GatewayLedger ledger) {
        this.delegate = delegate;
        this.ledger = ledger;
    }

    @Override
    public PaymentMethod supports() {
        return delegate.supports();
    }

    @Override
    public AuthResult authorize(BigDecimal amount, String currency, String holderId) {
        AuthResult result = delegate.authorize(amount, currency, holderId);
        if (result.approved()) {
            ledger.record(result.gatewayRef(), GatewayLedger.LedgerState.AUTHORIZED);
        }
        return result;
    }

    @Override
    public void capture(String gatewayRef) {
        delegate.capture(gatewayRef); // throws → nothing recorded
        ledger.record(gatewayRef, GatewayLedger.LedgerState.CAPTURED);
    }

    @Override
    public void voidAuth(String gatewayRef) {
        delegate.voidAuth(gatewayRef);
        ledger.record(gatewayRef, GatewayLedger.LedgerState.VOIDED);
    }

    @Override
    public void refund(String gatewayRef, BigDecimal amount, String reason) {
        delegate.refund(gatewayRef, amount, reason);
        ledger.record(gatewayRef, GatewayLedger.LedgerState.REFUNDED);
    }
}

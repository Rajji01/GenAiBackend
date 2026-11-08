package com.ticketing.payment.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

// Typed config for payment-service. Auth window and simulate-failure knobs
// bound from payment.* keys in application.yml.
@ConfigurationProperties(prefix = "payment")
public record PaymentProperties(Auth auth, Simulate simulate, Webhook webhook) {

    public PaymentProperties {
        if (webhook == null) webhook = new Webhook(null, 0);
    }

    public record Auth(int windowHours) {
        public Auth {
            if (windowHours <= 0) windowHours = 1;
        }
    }

    public record Simulate(boolean authorizeFailure, boolean captureFailure) {}

    // §3-14 walk 26 — webhook receiver (POST /webhooks/gateway). The secret
    // is shared with the gateway out of band; local default is a dev value
    // (a real deployment injects WEBHOOK_SECRET from Secrets Manager —
    // Week-4 pattern). Tolerance bounds the replay window.
    public record Webhook(String secret, long toleranceSeconds) {
        public Webhook {
            if (secret == null || secret.isBlank()) secret = "whsec_local_demo";
            if (toleranceSeconds <= 0) toleranceSeconds = 300;
        }
    }
}

package com.ticketing.payment.webhook;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.ticketing.payment.config.PaymentProperties;
import com.ticketing.payment.service.PaymentService;
import lombok.RequiredArgsConstructor;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.time.Instant;
import java.util.Map;

// §3-14 walk 26 — POST /webhooks/gateway: the async-confirm half of the
// real-gateway shape (§9 change #4). Rules a webhook endpoint lives by:
//
//   1. RAW BODY, verbatim. The signature covers the exact bytes on the
//      wire — binding to a DTO and re-serializing would verify OUR
//      formatting, not the gateway's. @RequestBody String, parsed only
//      AFTER the signature passes.
//   2. 401 before parsing. An unsigned/forged/stale request never reaches
//      the JSON parser, let alone the state machine.
//   3. ACK fast, 2xx generously. Gateways redeliver non-2xx forever; a
//      malformed-but-authentic body or an unknown event type gets logged
//      and ACKED (400 would mean infinite redelivery of a permanently
//      broken message). Only auth failures refuse.
//   4. Idempotent core. Redelivery of a processed event is absorbed by
//      the payment state machine (see PaymentService.applyGatewayEvent).
//
// Local drill (no real gateway needed): compute the signature with
// openssl and curl it — the recipe lives in ticketing README walk-26 and
// the Postman folder. That's the "Rajat can test it himself" story.
@RestController
@RequestMapping("/webhooks")
@RequiredArgsConstructor
public class WebhookController {

    private static final Logger log = LoggerFactory.getLogger(WebhookController.class);

    static final String TIMESTAMP_HEADER = "X-Gateway-Timestamp";
    static final String SIGNATURE_HEADER = "X-Gateway-Signature";

    private final PaymentService paymentService;
    private final PaymentProperties properties;
    private final ObjectMapper objectMapper;

    @PostMapping("/gateway")
    public ResponseEntity<Map<String, String>> receive(
            @RequestBody String rawBody,
            @RequestHeader(value = TIMESTAMP_HEADER, required = false) String timestamp,
            @RequestHeader(value = SIGNATURE_HEADER, required = false) String signature) {

        PaymentProperties.Webhook cfg = properties.webhook();
        boolean ok = WebhookSignatureVerifier.verify(
                cfg.secret(), timestamp, signature, rawBody,
                cfg.toleranceSeconds(), Instant.now().getEpochSecond());
        if (!ok) {
            // Deliberately the same body for missing/stale/forged — an
            // attacker probing the endpoint learns nothing about WHICH
            // check failed (the auth 401-uniformity lesson from narration).
            log.warn("webhook_rejected reason=bad_signature");
            return ResponseEntity.status(401).body(Map.of("error", "invalid signature"));
        }

        String type;
        String gatewayRef;
        String reason;
        String eventId;
        try {
            JsonNode node = objectMapper.readTree(rawBody);
            type = node.path("type").asText(null);
            gatewayRef = node.path("gatewayRef").asText(null);
            reason = node.hasNonNull("reason") ? node.get("reason").asText() : null;
            // Walk 34 — the event's own id (Stripe's evt_…). Optional: an
            // older payload without one just skips the ledger fast-path.
            eventId = node.path("eventId").asText(null);
        } catch (Exception parse) {
            // Authentic but malformed: ack + log (rule 3) — redelivering a
            // permanently broken body forever helps nobody.
            log.warn("webhook_malformed error={}", parse.getMessage());
            return ResponseEntity.ok(Map.of("result", "ignored_malformed"));
        }
        if (type == null || gatewayRef == null) {
            log.warn("webhook_missing_fields type={} gatewayRef={}", type, gatewayRef);
            return ResponseEntity.ok(Map.of("result", "ignored_missing_fields"));
        }

        String result = paymentService.applyGatewayEvent(type, gatewayRef, reason, eventId);
        return ResponseEntity.ok(Map.of("result", result));
    }
}

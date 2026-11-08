package com.ticketing.payment.webhook;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

// §3-14 walk 26 — the §9 review's change #4 ("real gateway shape"), first
// half: a webhook receiver that can PROVE who's calling. Scheme = Stripe's:
//
//   signed_payload = "<unix-ts>.<raw body>"
//   signature      = hex(HMAC-SHA256(secret, signed_payload))
//
// sent as X-Gateway-Timestamp + X-Gateway-Signature. Three attacks, three
// defenses, each one line of this class:
//
//   FORGERY  — attacker posts a fake "payment.captured": no secret, no valid
//              HMAC. The signature covers the RAW body bytes, so the body
//              can't be swapped under a valid signature either.
//   REPLAY   — attacker records a legit webhook and re-sends it tomorrow:
//              the timestamp is INSIDE the signed payload (can't be bumped
//              without the secret), and verify() rejects anything older than
//              the tolerance window. Inside the window, replays are absorbed
//              by the idempotent state machine (CAPTURED → captured = no-op).
//   TIMING   — comparing hex strings with equals() leaks where the first
//              wrong byte is; MessageDigest.isEqual is constant-time.
//
// Plain utility (no Spring) so the exact bytes-on-the-wire math is runnable
// standalone — the openssl parity drill in REDIS_LAB/README recomputes the
// same signature from bash and must match this class byte for byte.
public final class WebhookSignatureVerifier {

    private WebhookSignatureVerifier() {
    }

    /** hex(HMAC-SHA256(secret, timestamp + "." + rawBody)) — the gateway's side. */
    public static String computeSignature(String secret, String timestamp, String rawBody) {
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(secret.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
            byte[] raw = mac.doFinal((timestamp + "." + rawBody).getBytes(StandardCharsets.UTF_8));
            StringBuilder hex = new StringBuilder(raw.length * 2);
            for (byte b : raw) {
                hex.append(Character.forDigit((b >> 4) & 0xf, 16)).append(Character.forDigit(b & 0xf, 16));
            }
            return hex.toString();
        } catch (Exception e) {
            // HmacSHA256 is JRE-mandatory; this is unreachable in practice.
            throw new IllegalStateException("HMAC unavailable", e);
        }
    }

    /**
     * @param nowEpochSeconds injectable clock (test seam, same instinct as
     *                        the circuit breaker / job queue clocks)
     * @return true only for a fresh, correctly signed request.
     */
    public static boolean verify(String secret, String timestampHeader, String signatureHeader,
                                 String rawBody, long toleranceSeconds, long nowEpochSeconds) {
        if (timestampHeader == null || signatureHeader == null || rawBody == null) {
            return false;
        }
        long ts;
        try {
            ts = Long.parseLong(timestampHeader.trim());
        } catch (NumberFormatException nfe) {
            return false;
        }
        if (Math.abs(nowEpochSeconds - ts) > toleranceSeconds) {
            return false; // stale (replayed) or wildly skewed clock
        }
        String expected = computeSignature(secret, timestampHeader.trim(), rawBody);
        return MessageDigest.isEqual(
                expected.getBytes(StandardCharsets.UTF_8),
                signatureHeader.trim().toLowerCase().getBytes(StandardCharsets.UTF_8));
    }
}

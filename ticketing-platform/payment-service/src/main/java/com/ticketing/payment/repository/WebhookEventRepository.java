package com.ticketing.payment.repository;

import com.ticketing.payment.entity.WebhookEvent;
import org.springframework.data.jpa.repository.JpaRepository;

// Walk 34 — the webhook event ledger. existsById is the dedup fast-path;
// save is the best-effort post-commit record (a concurrent duplicate's
// insert loses on the PK and is caught + logged, never propagated).
public interface WebhookEventRepository extends JpaRepository<WebhookEvent, String> {
}

package com.ticketing.booking.outbox;

import com.ticketing.booking.config.BookingProperties;
import com.ticketing.booking.filter.CorrelationIdFilter;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.slf4j.MDC;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

import java.util.Map;

// Week 3 Day 5's transport, unchanged in behavior — §3-14 walk 20 only
// moved it behind the EventBus interface (booking.outbox.transport=http,
// the default). HTTP-pushes each event to notification-service's
// /notifications/receive webhook.
//
// The push is INTENTIONALLY simple — no Resilience4j retry/CB wrapping.
// The outbox poller is already the retry mechanism: if publish throws,
// the row stays unpublished and the next tick retries. At-least-once
// outbox only needs the transport to be honest about failure.
//
// Point-to-point trade-off (why the stream transport exists): this bean
// knows notification-service's URL, and exactly ONE consumer gets the
// event. Add an analytics-service tomorrow and you're writing a second
// POST into this class — fan-out by code change. A stream fans out by
// consumers joining, publisher untouched.
@Component
@ConditionalOnProperty(name = "booking.outbox.transport", havingValue = "http", matchIfMissing = true)
public class HttpEventBus implements EventBus {

    private static final Logger log = LoggerFactory.getLogger(HttpEventBus.class);

    private final RestClient restClient;

    public HttpEventBus(BookingProperties properties) {
        int timeoutMs = (int) properties.notification().timeout().toMillis();
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(timeoutMs);
        factory.setReadTimeout(timeoutMs);

        this.restClient = RestClient.builder()
                .baseUrl(properties.notification().baseUrl())
                .requestFactory(factory)
                .requestInterceptor((request, body, execution) -> {
                    String cid = MDC.get(CorrelationIdFilter.MDC_KEY);
                    if (cid != null) {
                        request.getHeaders().add(CorrelationIdFilter.HEADER, cid);
                    }
                    return execution.execute(request, body);
                })
                .build();
    }

    @Override
    public void publish(String eventId, String eventType, String payload) {
        try {
            restClient.post()
                    .uri("/notifications/receive")
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(Map.of(
                            "eventId", eventId,
                            "eventType", eventType,
                            "payload", payload
                    ))
                    .retrieve()
                    .toBodilessEntity();
            log.info("event_published transport=http eventId={} type={} to=notification-service", eventId, eventType);
        } catch (RuntimeException ex) {
            // Fail-out to the caller (OutboxPublisher). Outbox row stays
            // unpublished; next poll retries. That's the at-least-once
            // guarantee's whole enforcement mechanism.
            log.warn("event_publish_failed transport=http eventId={} type={} reason={}", eventId, eventType, ex.getMessage());
            throw ex;
        }
    }
}
